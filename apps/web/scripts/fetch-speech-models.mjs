// Puts what in-browser captions need under public/, so the app serves it itself (docs/circle-video-calls/README.md):
//   public/models/moonshine-base-ONNX/   speech to text (onnx-community/moonshine-base-ONNX on Hugging Face)
//   public/models/silero-vad/            the speech detector (onnx-community/silero-vad)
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
const MODELS = {
	"moonshine-base-ONNX": [
		"config.json",
		"generation_config.json",
		"preprocessor_config.json",
		"tokenizer.json",
		"tokenizer_config.json",
		"special_tokens_map.json",
		"onnx/encoder_model_quantized.onnx", // 8-bit: as accurate as full precision here, a quarter of the size
		"onnx/decoder_model_merged_quantized.onnx",
	],
	"silero-vad": ["onnx/model.onnx"],
};

async function download(model, file) {
	const dest = join(pub, "models", model, file);
	if (existsSync(dest) && statSync(dest).size > 0) return;
	mkdirSync(dirname(dest), { recursive: true });
	const url = `https://huggingface.co/onnx-community/${model}/resolve/main/${file}`;
	const res = await fetch(url);
	if (!res.ok || !res.body) throw new Error(`${url}: ${res.status}`);
	await pipeline(Readable.fromWeb(res.body), createWriteStream(`${dest}.part`));
	renameSync(`${dest}.part`, dest);
	console.log(`  ${model}/${file} (${(statSync(dest).size / 1e6).toFixed(1)} MB)`);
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

for (const [model, files] of Object.entries(MODELS)) {
	console.log(`${model} → public/models/${model}`);
	for (const f of files) await download(model, f);
}
copyRuntime();
