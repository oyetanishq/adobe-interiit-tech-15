/**
 * Cuts one person's microphone into utterances for speech to text (docs/community/circle-video-calls.md). It is fed
 * 32 ms frames of 16 kHz audio, each with the speech detector's probability (Silero VAD, in speech.worker.ts), and
 * says when to transcribe:
 *
 * - "final": an utterance has ended (a real pause, not a comma), so its text goes into the transcript;
 * - "partial": the last few seconds of what's being said, about once a second, for live captions only (the whole
 *   utterance would cost more to transcribe each time than the second of speech it adds, and fall behind).
 *
 * Cut-offs are what this is for: two thresholds (start above `enter`, keep going above `exit`) so a dip mid-word
 * doesn't end anything; ~0.9 s of silence to end; ~0.3 s kept from before the start so the first word isn't
 * clipped; and a long monologue is split at its quietest moment, never at a fixed length mid-word.
 *
 * No DOM or model here, so it is tested on its own (tests/segmenter.test.ts).
 */

export const RATE = 16000;
export const FRAME = 512;
export const FRAME_MS = (FRAME / RATE) * 1000; // 32 ms

export interface SegmenterOptions {
	enter: number; // probability that starts speech
	exit: number; // below this a frame counts as silence
	endSilenceMs: number; // this much silence ends an utterance
	prePadMs: number; // kept from before speech starts
	tailMs: number; // silence kept after the last speech
	minSpeechMs: number; // shorter bursts (a cough, a click) are dropped
	maxMs: number; // longer speech is split at its quietest point (long audio also makes the model repeat itself)
	partialEveryMs: number; // how often to offer a live caption while someone talks
	partialWindowMs: number; // how much of the end of the utterance a live caption covers
}

export const DEFAULTS: SegmenterOptions = {
	enter: 0.5,
	exit: 0.3,
	endSilenceMs: 900,
	prePadMs: 320,
	tailMs: 200,
	minSpeechMs: 250,
	maxMs: 12000,
	partialEveryMs: 1000,
	partialWindowMs: 6000,
};

export interface Piece {
	kind: "final" | "partial";
	audio: Float32Array;
	start_ms: number; // on the caller's clock (the `at` it passes in), the start of the first frame
	end_ms: number; // the end of the last frame with speech
}

interface Frame {
	audio: Float32Array;
	p: number;
	at: number; // the caller's clock at the end of this frame
}

const frames = (ms: number) => Math.max(1, Math.round(ms / FRAME_MS));

export class Segmenter {
	private o: SegmenterOptions;
	private pre: Frame[] = [];
	private cur: Frame[] = [];
	private speaking = false;
	private silent = 0; // frames of silence in a row, at the end of `cur`
	private voiced = 0; // frames above `enter` in `cur`
	private partialAt = 0; // `cur.length` when the last partial was offered

	constructor(options: Partial<SegmenterOptions> = {}) {
		this.o = { ...DEFAULTS, ...options };
	}

	push(audio: Float32Array, p: number, at: number): Piece[] {
		const f: Frame = { audio, p, at };
		if (!this.speaking) {
			if (p >= this.o.enter) {
				this.speaking = true;
				this.cur = [...this.pre, f];
				this.pre = [];
				this.voiced = 1;
				this.silent = 0;
				this.partialAt = 0;
			} else {
				this.pre.push(f);
				if (this.pre.length > frames(this.o.prePadMs)) this.pre.shift();
			}
			return [];
		}

		this.cur.push(f);
		if (p >= this.o.exit) {
			this.silent = 0;
			if (p >= this.o.enter) this.voiced += 1;
		} else this.silent += 1;

		if (this.silent >= frames(this.o.endSilenceMs)) return this.end();

		const out: Piece[] = [];
		if (this.cur.length >= frames(this.o.maxMs)) {
			const piece = this.split();
			if (piece) out.push(piece);
		}
		if (this.cur.length - this.partialAt >= frames(this.o.partialEveryMs) && this.voiced >= frames(this.o.minSpeechMs)) {
			this.partialAt = this.cur.length;
			out.push(this.piece("partial", this.cur.slice(this.windowStart())));
		}
		return out;
	}

	/** Where a live caption's window starts: the quietest frame of its first second, so it starts between words. */
	private windowStart(): number {
		const from = this.cur.length - frames(this.o.partialWindowMs);
		if (from <= 0) return 0;
		let best = from;
		for (let i = from; i < Math.min(this.cur.length, from + frames(1000)); i++) if (this.cur[i].p < this.cur[best].p) best = i;
		return best;
	}

	/** End whatever is being said now (mute, leaving, turning captions off). */
	flush(): Piece[] {
		return this.speaking ? this.end() : [];
	}

	/** Someone is talking: past a cough's length of real speech (`minSpeechMs`), and not yet a long enough pause to
	 * end it. Interview Studio uses this to know when the student starts and stops answering. */
	get talking(): boolean {
		return this.speaking && this.voiced >= frames(this.o.minSpeechMs);
	}

	/** Forget everything heard so far without transcribing it: what the microphone picked up while it was meant to be
	 * deaf (the interviewer's own voice from the speakers). */
	reset(): void {
		this.pre = [];
		this.cur = [];
		this.speaking = false;
		this.silent = 0;
		this.voiced = 0;
		this.partialAt = 0;
	}

	private end(): Piece[] {
		// keep a little of the trailing silence, and carry the rest over as the next utterance's lead-in
		const keep = this.cur.length - this.silent + Math.min(this.silent, frames(this.o.tailMs));
		const spoken = this.cur.slice(0, keep);
		const enough = this.voiced >= frames(this.o.minSpeechMs);
		this.pre = this.cur.slice(keep).slice(-frames(this.o.prePadMs));
		this.cur = [];
		this.speaking = false;
		this.silent = 0;
		this.voiced = 0;
		this.partialAt = 0;
		return enough ? [this.piece("final", spoken)] : [];
	}

	/** Too long without a pause: cut at the least speech-like frame of the last few seconds, keep the rest going. */
	private split(): Piece | null {
		const n = this.cur.length;
		const from = Math.max(frames(this.o.minSpeechMs), n - frames(4000));
		let cut = n - 1;
		for (let i = from; i < n - 1; i++) if (this.cur[i].p < this.cur[cut].p) cut = i;
		const head = this.cur.slice(0, cut + 1);
		this.cur = this.cur.slice(cut + 1);
		this.voiced = this.cur.filter((f) => f.p >= this.o.enter).length;
		this.partialAt = 0;
		return head.length ? this.piece("final", head) : null;
	}

	private piece(kind: Piece["kind"], list: Frame[]): Piece {
		const audio = new Float32Array(list.length * FRAME);
		list.forEach((f, i) => audio.set(f.audio, i * FRAME));
		let last = list.length - 1;
		while (last > 0 && list[last].p < this.o.exit) last--;
		return { kind, audio, start_ms: list[0].at - FRAME_MS, end_ms: list[last].at };
	}
}
