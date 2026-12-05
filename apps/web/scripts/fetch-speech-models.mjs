// Puts what in-browser speech needs under public/, so the app serves it itself (docs/community/circle-video-calls.md,
// docs/assessment/ai-interviewer.md):
//   public/models/moonshine-base-ONNX/   speech to text (onnx-community/moonshine-base-ONNX on Hugging Face)
//   public/models/silero-vad/            the speech detector (onnx-community/silero-vad)
//   public/models/phonon-31m-en/         the interviewer's voice: text to speech (gradium/phonon-31m-en, Apache 2.0)
//   public/models/phonon-voices/         its speakers (gradium/phonon-voices, Apache 2.0): Russell only
//   public/ort/                          onnxruntime-web's WebAssembly files, copied from node_modules
// Run at build time (the web Dockerfile does), never by the running app: the browser then fetches only from our
// own server. Usage: node scripts/fetch-speech-models.mjs
import { copyFileSync, createWriteStream, existsSync, mkdirSync, readdirSync, renameSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { Readable } from "node:stream";
import { pipeline } from "node:stream/promises";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const pub = join(here, "..", "public");
// Each model: its Hugging Face repo, the revision (a commit, so a rebuild gets the same files), and file → saved as
const MODELS = {
	"moonshine-base-ONNX": {
		repo: "onnx-community/moonshine-base-ONNX",
		revision: "main",
		files: [
		"config.json",
		"generation_config.json",
		"preprocessor_config.json",
		"tokenizer.json",
		"tokenizer_config.json",
		"special_tokens_map.json",
		"onnx/encoder_model_quantized.onnx", // 8-bit: as accurate as full precision here, a quarter of the size
		"onnx/decoder_model_merged_quantized.onnx",
		],
	},
	"silero-vad": { repo: "onnx-community/silero-vad", revision: "main", files: ["onnx/model.onnx"] },
	// The commit phonon-tts 0.8.1 itself loads by default (DEFAULT_MODEL in node_modules/phonon-tts/hub.js): 8-bit
	// weights only, which is what the browser runs
	"phonon-31m-en": {
		repo: "gradium/phonon-31m-en",
		revision: "92741c5b07d085ff840e26fea8ce43110b87852f",
		files: ["config.json", "tokenizer.json", "model.q8.gguf"],
	},
	// One speaker from the catalogue (voices.jsonl there lists them): Russell, an American adult male voice
	"phonon-voices": {
		repo: "gradium/phonon-voices",
		revision: "0ee17205f254b5abc43b266c8a0f215565c352f7",
		files: [["voices/_6Aslh2DxfmnRLmP.safetensors", "russell.safetensors"]],
	},
};

async function download(model, { repo, revision }, entry) {
	const [file, saveAs] = Array.isArray(entry) ? entry : [entry, entry];
	const dest = join(pub, "models", model, saveAs);
	if (existsSync(dest) && statSync(dest).size > 0) return;
	mkdirSync(dirname(dest), { recursive: true });
	const url = `https://huggingface.co/${repo}/resolve/${revision}/${file}`;
	const res = await fetch(url);
	if (!res.ok || !res.body) throw new Error(`${url}: ${res.status}`);
	await pipeline(Readable.fromWeb(res.body), createWriteStream(`${dest}.part`));
	renameSync(`${dest}.part`, dest);
	console.log(`  ${model}/${saveAs} (${(statSync(dest).size / 1e6).toFixed(1)} MB)`);
}

function copyRuntime() {
	// the onnxruntime-web that transformers.js itself imports (pnpm keeps it beside transformers)
	const fromTransformers = createRequire(createRequire(import.meta.url).resolve("@huggingface/transformers"));
	const ortDist = dirname(fromTransformers.resolve("onnxruntime-web"));
	const out = join(pub, "ort");
	mkdirSync(out, { recursive: true });
	for (const f of readdirSync(ortDist)) {
		// the one build transformers.js loads (onnxruntime-web/webgpu), for WebGPU and the CPU alike
		if (/^ort-wasm-simd-threaded\.asyncify\.(wasm|mjs)$/.test(f)) copyFileSync(join(ortDist, f), join(out, f));
	}
	console.log(`  onnxruntime-web → public/ort (${readdirSync(out).length} files)`);
}

for (const [model, source] of Object.entries(MODELS)) {
	console.log(`${model} → public/models/${model}`);
	for (const f of source.files) await download(model, source, f);
}
copyRuntime();
