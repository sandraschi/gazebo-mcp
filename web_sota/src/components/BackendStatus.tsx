import { useEffect, useRef, useState } from "react";
import { API_BASE, isTauri } from "../lib/api";

type State = "checking" | "up" | "down";

const MAX_DELAY_MS = 10_000;

/**
 * Banner shown while the backend is not answering /api/health.
 * Polls with backoff (1 s doubling to 10 s), keeps a slow heartbeat once up,
 * and inside the installed app also shows the shell's `backend-status`
 * errors and offers a restart through the `start_backend` command.
 */
export default function BackendStatus() {
	const [state, setState] = useState<State>("checking");
	const [detail, setDetail] = useState("");
	const [restarting, setRestarting] = useState(false);
	const delay = useRef(1000);

	useEffect(() => {
		let stopped = false;
		let timer: ReturnType<typeof setTimeout> | undefined;

		const probe = async () => {
			let ok = false;
			try {
				const r = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
				ok = r.ok;
			} catch {
				ok = false;
			}
			if (stopped) return;
			if (ok) {
				setState("up");
				setDetail("");
				delay.current = 1000;
				timer = setTimeout(probe, MAX_DELAY_MS);
			} else {
				setState("down");
				timer = setTimeout(probe, delay.current);
				delay.current = Math.min(delay.current * 2, MAX_DELAY_MS);
			}
		};
		probe();

		let unlisten: (() => void) | undefined;
		if (isTauri()) {
			import("@tauri-apps/api/event")
				.then(({ listen }) =>
					listen<string>("backend-status", (e) => {
						if (typeof e.payload === "string" && e.payload.startsWith("error")) setDetail(e.payload);
					}),
				)
				.then((fn) => {
					if (stopped) fn();
					else unlisten = fn;
				})
				.catch(() => {});
		}

		return () => {
			stopped = true;
			if (timer) clearTimeout(timer);
			if (unlisten) unlisten();
		};
	}, []);

	const restart = async () => {
		setRestarting(true);
		setDetail("");
		try {
			const { invoke } = await import("@tauri-apps/api/core");
			await invoke("start_backend");
		} catch (e) {
			setDetail(`error: ${String(e)}`);
		} finally {
			setRestarting(false);
		}
	};

	if (state !== "down") return null;
	return (
		<div
			data-testid="backend-status"
			role="alert"
			className="mb-4 flex items-center gap-3 rounded-lg border border-amber-700 bg-amber-950 px-4 py-2 text-sm text-amber-200"
		>
			<span>Backend not reachable. Retrying{detail ? ` (${detail})` : ""}.</span>
			{isTauri() && (
				<button
					type="button"
					data-testid="backend-restart"
					onClick={restart}
					disabled={restarting}
					className="rounded border border-amber-600 px-2 py-0.5 hover:bg-amber-900 disabled:opacity-50"
				>
					{restarting ? "Restarting..." : "Restart backend"}
				</button>
			)}
		</div>
	);
}
