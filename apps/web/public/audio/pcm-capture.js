/**
 * Study Together captions (docs/community/circle-video-calls.md): posts the microphone to the page as 16 kHz mono, in
 * frames of 512 samples (32 ms), for the speech worker. Runs in the browser's audio thread; nothing leaves it.
 *
 * The page normally runs this in a 16 kHz AudioContext, where the browser has already resampled the microphone
 * properly and this only cuts frames. Where it can't (Firefox), it gets the device's rate and resamples here: a
 * short low-pass (so high sounds don't fold down into the speech band) and linear interpolation.
 */
class PcmCapture extends AudioWorkletProcessor {
	constructor(options) {
		super();
		this.target = (options.processorOptions && options.processorOptions.targetRate) || 16000;
		this.step = sampleRate / this.target; // input samples per output sample (1 when the context is 16 kHz)
		this.frame = new Float32Array(512);
		this.filled = 0;
		this.pos = 0; // where the next output sample falls, in input samples from the start of this block
		this.prev = 0; // the last (filtered) input sample of the previous block
		this.lp = 0;
		// one-pole low-pass at about 7 kHz of the input rate, used only when resampling
		this.alpha = this.step > 1 ? 1 - Math.exp((-2 * Math.PI * 7000) / sampleRate) : 1;
	}

	emit(v) {
		this.frame[this.filled++] = v;
		if (this.filled === this.frame.length) {
			this.port.postMessage(this.frame, [this.frame.buffer]);
			this.frame = new Float32Array(512);
			this.filled = 0;
		}
	}

	process(inputs) {
		const input = inputs[0];
		if (!input || input.length === 0) return true;
		const ch = input[0];
		if (this.step === 1) {
			for (let i = 0; i < ch.length; i++) this.emit(ch[i]);
			return true;
		}
		const x = new Float32Array(ch.length);
		for (let i = 0; i < ch.length; i++) x[i] = this.lp += this.alpha * (ch[i] - this.lp);
		// output samples between the previous block's last sample (index -1) and this block's last
		while (this.pos < ch.length - 1) {
			const i = Math.floor(this.pos);
			const t = this.pos - i;
			const a = i < 0 ? this.prev : x[i];
			const b = x[i + 1];
			this.emit(a + (b - a) * t);
			this.pos += this.step;
		}
		this.pos -= ch.length;
		this.prev = x[ch.length - 1];
		return true;
	}
}

registerProcessor("pcm-capture", PcmCapture);
