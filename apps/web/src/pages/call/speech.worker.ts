/**
 * Speech to text for Study Together captions, inside the browser (docs/community/circle-video-calls.md).
 *
 * The page streams its own microphone here as 32 ms frames of 16 kHz audio. For each frame Silero VAD says how
 * likely it is to be speech; segmenter.ts turns that into utterances; Moonshine (base) turns each into text.
 * Moonshine's work grows with the length of the audio (Whisper always pays for 30 s), which is what makes live
 * captions affordable on a laptop's CPU.
 *
 * Runs on the CPU (WebAssembly), on several threads where the page is cross-origin isolated (the call page is, see
 * vite.config.ts and the nginx configs), otherwise on one. Both models are 8-bit: measured on noisy speech, the
 * full-precision encoder was no more accurate and four times the download (docs/community/circle-video-calls.md).
 *
 * Both models and the runtime come from our own server: /models/ (downloaded when the web image is built,
 * scripts/fetch-speech-models.mjs) and /ort/. Without these settings the library would fetch them from
 * huggingface.co and cdn.jsdelivr.net, which the app must never call.
 *
 * In:  {type: "load"}
 *      {type: "audio", frame: Float32Array (512 samples), at: ms} · {type: "flush"}
 *      {type: "reset"}: forget what was heard so far, untranscribed (Interview Studio, while the interviewer spoke)
 *      {type: "mark", id}: answered with "marked" once everything sent before it is done (an answer's last words)
 * Out: {type: "progress", value 0..1} · {type: "ready", threads}
 *      {type: "partial", text, start_ms} · {type: "final", text, start_ms, end_ms}
 *      {type: "talking", value: boolean, at} (someone started or stopped talking; segmenter.ts `talking`)
 *      {type: "marked", id} · {type: "behind", ms} (audio waiting to be processed) · {type: "error", message}
 */
import { AutoModel, env, pipeline, Tensor, type AutomaticSpeechRecognitionPipeline, type PreTrainedModel } from "@huggingface/transformers";
import { FRAME, RATE, Segmenter, type Piece } from "./segmenter";

export const SPEECH_MODEL = "moonshine-base-ONNX";

env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = "/models/";
const THREADS = self.crossOriginIsolated ? Math.max(1, Math.min(4, Math.floor((navigator.hardwareConcurrency || 4) / 2))) : 1;
const onnx = env.backends.onnx as { wasm?: { wasmPaths?: unknown; numThreads?: number; proxy?: boolean } };
if (onnx.wasm) {
	// transformers.js imports onnxruntime-web's WebGPU build, whose runtime (used for the CPU too) is the "asyncify" one
	onnx.wasm.wasmPaths = { mjs: "/ort/ort-wasm-simd-threaded.asyncify.mjs", wasm: "/ort/ort-wasm-simd-threaded.asyncify.wasm" };
	onnx.wasm.numThreads = THREADS; // more than one needs shared memory, which needs the isolated page
}

type In = { type: "load" } | { type: "audio"; frame: Float32Array; at: number } | { type: "flush" } | { type: "reset" } | { type: "mark"; id: number };

const post = (m: unknown) => (self as unknown as Worker).postMessage(m);

let asr: AutomaticSpeechRecognitionPipeline | null = null;
let vad: PreTrainedModel | null = null;
let vadState: Tensor | null = null;
const vadRate = new Tensor("int64", BigInt64Array.from([BigInt(RATE)]), []);
let loading: Promise<void> | null = null;
const seg = new Segmenter();
const queue: In[] = [];
let busy = false;
let partialsFrom = 0; // live captions wait until the last one has been paid for
let talking = false; // as last told to the page

async function load() {
	const files = new Map<string, number>();
	const progress_callback = (p: { status: string; file?: string; progress?: number }) => {
		if (p.status === "progress" && p.file) {
			files.set(p.file, (p.progress ?? 0) / 100);
			const values = [...files.values()];
			post({ type: "progress", value: values.reduce((a, b) => a + b, 0) / Math.max(values.length, 1) });
		}
	};
	vad = await AutoModel.from_pretrained("silero-vad", { config: { model_type: "custom" } as never, dtype: "fp32", device: "wasm" });
	resetVad();
	asr = (await pipeline("automatic-speech-recognition", SPEECH_MODEL, { device: "wasm", dtype: "q8", progress_callback })) as AutomaticSpeechRecognitionPipeline;
	await asr(new Float32Array(RATE)); // warm up, so the first sentence isn't the slow one
}

function resetVad() {
	vadState = new Tensor("float32", new Float32Array(2 * 1 * 128), [2, 1, 128]);
}

async function speechProbability(frame: Float32Array): Promise<number> {
	const out = (await vad!({ input: new Tensor("float32", frame, [1, FRAME]), sr: vadRate, state: vadState! })) as { output: Tensor; stateN: Tensor };
	vadState = out.stateN;
	return (out.output.data as Float32Array)[0];
}

async function transcribe(audio: Float32Array): Promise<string> {
	// Moonshine says ~6 tokens a second of speech at most; a cap stops it repeating itself on noise
	const max_new_tokens = Math.min(240, Math.ceil((audio.length / RATE) * 6.5) + 6);
	const out = (await asr!(audio, { max_new_tokens } as never)) as { text: string } | { text: string }[];
	return (Array.isArray(out) ? out.map((o) => o.text).join(" ") : out.text).trim();
}

async function handle(piece: Piece, backlog: number) {
	if (piece.kind === "partial") {
		// behind, or the last caption took longer than the speech it covered: skip this one, never the transcript
		if (backlog > 8 || performance.now() < partialsFrom) return;
		const t = performance.now();
		const text = await transcribe(piece.audio);
		partialsFrom = performance.now() + (performance.now() - t);
		if (text) post({ type: "partial", text, start_ms: Math.round(piece.start_ms) });
		return;
	}
	const text = await transcribe(piece.audio);
	if (!text) return;
	post({ type: "final", text, start_ms: Math.round(piece.start_ms), end_ms: Math.round(piece.end_ms) });
}

/** One frame at a time, in order. Frames that arrive while a sentence is being transcribed wait in the queue. */
async function pump() {
	if (busy || !asr || !vad) return;
	busy = true;
	try {
		while (queue.length) {
			const m = queue.shift()!;
			let pieces: Piece[] = [];
			let at = 0;
			if (m.type === "flush") {
				pieces = seg.flush();
				resetVad();
			} else if (m.type === "reset") {
				seg.reset();
				resetVad();
			} else if (m.type === "mark") {
				post({ type: "marked", id: m.id });
				continue;
			} else if (m.type === "audio") {
				pieces = seg.push(m.frame, await speechProbability(m.frame), m.at);
				at = m.at;
			}
			// before the transcription, which can take a while: the page reacts to the pause itself
			if (seg.talking !== talking) {
				talking = seg.talking;
				post({ type: "talking", value: talking, at });
			}
			for (const p of pieces) await handle(p, queue.length);
			if (queue.length > 60) post({ type: "behind", ms: Math.round(queue.length * ((FRAME / RATE) * 1000)) });
		}
	} catch (err) {
		post({ type: "error", message: err instanceof Error ? err.message : String(err) });
	} finally {
		busy = false;
	}
}

self.onmessage = async (e: MessageEvent<In>) => {
	const m = e.data;
	if (m.type === "load") {
		try {
			loading ??= load();
			await loading;
			post({ type: "ready", threads: THREADS });
			void pump();
		} catch (err) {
			loading = null;
			post({ type: "error", message: err instanceof Error ? err.message : String(err) });
		}
		return;
	}
	queue.push(m);
	void pump();
};
