import { create } from "zustand";
import { API_BASE } from "../lib/api";

export interface ProviderModel {
	name: string;
}

const FALLBACK_MODEL = "llama3.2:3b";

interface LlmState {
	providers: Record<string, ProviderModel[]>;
	selectedProvider: string;
	selectedModel: string;
	loaded: boolean;
	load: () => Promise<void>;
	select: (provider: string, model: string) => void;
}

/** Global LLM provider/model state (WEBAPP_SOTA §VI). Persisted to localStorage. */
export const useLlmStore = create<LlmState>()((set, get) => ({
	providers: {},
	selectedProvider: typeof window === "undefined" ? "ollama" : localStorage.getItem("llm_provider") || "ollama",
	selectedModel: typeof window === "undefined" ? FALLBACK_MODEL : localStorage.getItem("llm_model") || FALLBACK_MODEL,
	loaded: false,
	load: async () => {
		if (get().loaded) return;
		const savedProvider = localStorage.getItem("llm_provider") || "ollama";
		const savedModel = localStorage.getItem("llm_model") || FALLBACK_MODEL;
		try {
			const r = await fetch(`${API_BASE}/api/llm/providers`);
			const d = await r.json();
			let model = savedModel;
			if (Array.isArray(d.ollama) && d.ollama.length > 0) {
				const names = d.ollama.map((m: ProviderModel) => m.name);
				if (!names.includes(savedModel)) model = names[0];
			}
			set({ providers: d, selectedProvider: savedProvider, selectedModel: model, loaded: true });
		} catch {
			set({
				providers: { ollama: [{ name: FALLBACK_MODEL }] },
				selectedProvider: savedProvider,
				selectedModel: savedModel,
				loaded: true,
			});
		}
	},
	select: (provider: string, model: string) => {
		localStorage.setItem("llm_provider", provider);
		localStorage.setItem("llm_model", model);
		set({ selectedProvider: provider, selectedModel: model });
	},
}));
