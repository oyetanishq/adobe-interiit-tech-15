import { create } from "zustand";

interface ToastState {
	message: string | null;
	id: number;
	show: (message: string) => void;
	clear: () => void;
}

/** One short message at a time, bottom right, gone after a few seconds (see components/fork/toaster). */
export const useToast = create<ToastState>((set) => ({
	message: null,
	id: 0,
	show: (message) => set((s) => ({ message, id: s.id + 1 })),
	clear: () => set({ message: null }),
}));

export const toast = (message: string) => useToast.getState().show(message);
