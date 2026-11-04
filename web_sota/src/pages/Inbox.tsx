import { useCallback, useEffect, useState } from "react";
import { API_BASE } from "../lib/api";

interface LogEntry {
	id: string;
	timestamp: string;
	level: string;
	kind: string;
	detail: string;
	meta: Record<string, unknown>;
}

const PAGE_SIZE = 25;

export default function Inbox() {
	const [entries, setEntries] = useState<LogEntry[]>([]);
	const [total, setTotal] = useState(0);
	const [error, setError] = useState("");
	const [loading, setLoading] = useState(true);
	const [search, setSearch] = useState("");
	const [level, setLevel] = useState("");
	const [kind, setKind] = useState("");
	const [sort, setSort] = useState("desc");
	const [page, setPage] = useState(0);

	const fetchLogs = useCallback(async () => {
		setLoading(true);
		setError("");
		try {
			const params = new URLSearchParams({
				limit: String(PAGE_SIZE),
				offset: String(page * PAGE_SIZE),
				sort,
			});
			if (search) params.set("search", search);
			if (level) params.set("level", level);
			if (kind) params.set("kind", kind);
			const r = await fetch(`${API_BASE}/api/logs?${params}`);
			if (!r.ok) throw new Error(`HTTP ${r.status}`);
			const d = await r.json();
			setEntries(d.entries || []);
			setTotal(d.total ?? 0);
		} catch (e) {
			setError(String(e));
		} finally {
			setLoading(false);
		}
	}, [page, search, level, kind, sort]);

	useEffect(() => {
		fetchLogs();
	}, [fetchLogs]);

	const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

	return (
		<div className="max-w-5xl" data-testid="inbox-page">
			<h1 className="text-2xl font-bold mb-2">Inbox</h1>
			<p className="text-sm text-slate-400 mb-6" data-testid="inbox-count">
				Live activity feed from the backend log buffer — {total} entries.
			</p>

			<div className="flex gap-3 mb-4 flex-wrap">
				<input
					data-testid="inbox-search"
					className="flex-1 min-w-48 bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-sm"
					placeholder="Search activity..."
					value={search}
					onChange={(e) => {
						setSearch(e.target.value);
						setPage(0);
					}}
				/>
				<select
					data-testid="inbox-level"
					className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-sm"
					value={level}
					onChange={(e) => {
						setLevel(e.target.value);
						setPage(0);
					}}
				>
					<option value="">All levels</option>
					<option value="DEBUG">DEBUG</option>
					<option value="INFO">INFO</option>
					<option value="WARNING">WARNING</option>
					<option value="ERROR">ERROR</option>
				</select>
				<input
					data-testid="inbox-kind"
					className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-sm w-32"
					placeholder="kind…"
					value={kind}
					onChange={(e) => {
						setKind(e.target.value);
						setPage(0);
					}}
				/>
				<button
					data-testid="inbox-sort"
					className="bg-slate-700 hover:bg-slate-600 text-xs px-3 py-2 rounded-lg border border-slate-600"
					onClick={() => {
						setSort((s) => (s === "desc" ? "asc" : "desc"));
						setPage(0);
					}}
				>
					{sort === "desc" ? "Newest first" : "Oldest first"}
				</button>
			</div>

			{loading && <div className="text-sm text-slate-400">Loading activity…</div>}
			{error && !loading && (
				<div className="text-sm text-yellow-400 bg-slate-800 border border-slate-700 rounded-lg p-3">
					Activity feed unreachable: {error}. Is the backend (10991) running?
					<button className="ml-3 underline" onClick={fetchLogs}>
						Retry
					</button>
				</div>
			)}
			{!loading && !error && entries.length === 0 && (
				<div className="text-sm text-slate-500 bg-slate-800 border border-slate-700 rounded-lg p-6 text-center">
					No activity yet. Start a simulation or load a world — events land here.
				</div>
			)}

			{!loading && !error && entries.length > 0 && (
				<div className="bg-slate-800 rounded-xl border border-slate-700 overflow-hidden" data-testid="inbox-list">
					{entries.map((e) => (
						<div key={e.id} className="px-4 py-2.5 border-b border-slate-700 last:border-0">
							<div className="flex items-center gap-2 text-xs">
								<span
									className={`px-1.5 py-0.5 rounded font-mono ${
										e.level === "ERROR"
											? "bg-red-900 text-red-300"
											: e.level === "WARNING"
												? "bg-amber-900 text-amber-300"
												: "bg-slate-700 text-slate-300"
									}`}
								>
									{e.level}
								</span>
								<span className="font-mono text-cyan-300">{e.kind}</span>
								<span className="text-slate-500 font-mono ml-auto">{e.timestamp}</span>
							</div>
							<div className="text-sm text-slate-200 mt-0.5 break-words">{e.detail}</div>
						</div>
					))}
				</div>
			)}

			{pageCount > 1 && (
				<div className="flex items-center gap-3 mt-4" data-testid="inbox-pagination">
					<button
						className="bg-slate-700 hover:bg-slate-600 disabled:opacity-40 text-xs px-3 py-1.5 rounded-lg border border-slate-600"
						disabled={page === 0}
						onClick={() => setPage((p) => Math.max(0, p - 1))}
					>
						Prev
					</button>
					<span className="text-xs text-slate-400">
						Page {page + 1} of {pageCount}
					</span>
					<button
						className="bg-slate-700 hover:bg-slate-600 disabled:opacity-40 text-xs px-3 py-1.5 rounded-lg border border-slate-600"
						disabled={page >= pageCount - 1}
						onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
					>
						Next
					</button>
				</div>
			)}
		</div>
	);
}
