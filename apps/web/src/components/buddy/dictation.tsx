import { useEffect, useRef, useState } from "react";
import { Mic, Square } from "lucide-react";

type Recognition = {
	lang: string;
	onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
	onerror: (() => void) | null;
	onend: (() => void) | null;
	start(): void;
	stop(): void;
	abort(): void;
};
type SpeechWindow = Window & {
	SpeechRecognition?: new () => Recognition;
	webkitSpeechRecognition?: new () => Recognition;
};

export default function Dictation({ disabled, onText }: { disabled: boolean; onText: (text: string) => void }) {
	const session = useRef<Recognition | null>(null);
	const [listening, setListening] = useState(false);
	const [notice, setNotice] = useState("");
	useEffect(() => () => {
		const active = session.current;
		if (active) {
			active.onresult = active.onerror = active.onend = null;
			active.abort();
		}
	}, []);

	function toggle() {
		if (session.current) { session.current.stop(); return; }
		const browser = window as SpeechWindow;
		const Engine = browser.SpeechRecognition ?? browser.webkitSpeechRecognition;
		if (!Engine) { setNotice("Voice input is unavailable in this browser. Type your request below."); return; }
		const active = new Engine();
		session.current = active;
		active.lang = navigator.language;
		active.onresult = (event) => {
			const text = event.results[0]?.[0]?.transcript.trim();
			if (text) { onText(text); setNotice("Review your message, then send."); }
		};
		active.onerror = () => setNotice("Couldn’t hear you. Check microphone access or type your request.");
		active.onend = () => { session.current = null; setListening(false); };
		try { active.start(); setListening(true); setNotice("Listening…"); }
		catch { session.current = null; setNotice("Microphone unavailable. Type your request below."); }
	}

	return <>
		{notice && <span className="calendar-voice-status" role="status">{notice}</span>}
		<button type="button" className="buddy-icon calendar-mic" disabled={disabled} onClick={toggle} aria-pressed={listening} aria-label={listening ? "Stop dictation" : "Dictate a schedule change"} title={listening ? "Stop dictation" : "Dictate a schedule change"}>
			{listening ? <Square size={16} /> : <Mic size={18} />}
		</button>
	</>;
}
