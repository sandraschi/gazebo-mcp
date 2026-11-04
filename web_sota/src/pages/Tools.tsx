import { useEffect, useMemo, useState } from "react";
import { API_BASE } from "../lib/api";

interface McpTool {
	name: string;
	description: string;
	annotations: Record<string, unknown> | null;
}

const PAGE_SIZE = 10;

function annotationBadge(tool: McpTool): { label: string; tone: string } {
	const a = tool.annotations || {};
	if (a.destructiveHint) return { label: "DESTRUCTIVE", tone: "bg-red-900 text-red-300" };
	if (a.readOnlyHint) return { label: "READ_ONLY", tone: "bg-green-900 text-green-300" };
	return { label: "MUTATING", tone: "bg-amber-900 text-amber-300" };
}

export default function Tools() {
	const [tools, setTools] = useState<McpTool[]>([]);
	const [error, setError] = useState("");
	const [loading, setLoading] = useState(true);
	const [search, setSearch] = useState("");
	const [filter, setFilter] = useState("all");
	const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
	const [page, setPage] = useState(0);

	useEffect(() => {
		fetch(`${API_BASE}/api/tools`)
			.then(async (r) => {
				if (!r.ok) throw new Error(`HTTP ${r.status}`);
				const d = await r.json();
				setTools(d.tools || []);
			})
			.catch((e) => setError(String(e)))
			.finally(() => setLoading(false));
	}, []);

	const filtered = useMemo(() => {
		const q = search.toLowerCase();
		let list = tools.filter(
			(t) =>
				(t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q)) &&
				(filter === "all" || annotationBadge(t).label === filter),
		);
		list = [...list].sort((a, b) => (sortDir === "asc" ? a.name.localeCompare(b.name) : b.name.localeCompare(a.name)));
		return list;
	}, [tools, search, filter, sortDir]);

	const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
	const pageItems = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

	return (
		<div className="max-w-5xl" data-testid="tools-page">
			<h1 className="text-2xl font-bold mb-2">MCP Tools</h1>
			<p className="text-sm text-slate-400 mb-6" data-testid="tools-count">
				Live catalog from the running server — {filtered.length} of {tools.length} tools.
			</p>

			<div className="flex gap-3 mb-4 flex-wrap">
				<input
					data-testid="tools-search"
					className="flex-1 min-w-48 bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-sm"
					placeholder="Search tools..."
					value={search}
					onChange={(e) => {
						setSearch(e.target.value);
						setPage(0);
					}}
				/>
				<select
					data-testid="tools-filter"
					className="bg-slate-700 border border-slate-600 rounded-lg px-3 py-2 text-sm"
					value={filter}
					onChange={(e) => {
						setFilter(e.target.value);
						setPage(0);
					}}
				>
					<option value="all">All annotations</option>
					<option value="READ_ONLY">READ_ONLY</option>
					<option value="MUTATING">MUTATING</option>
					<option value="DESTRUCTIVE">DESTRUCTIVE</option>
				</select>
				<button
					data-testid="tools-sort"
					className="bg-slate-700 hover:bg-slate-600 text-xs px-3 py-2 rounded-lg border border-slate-600"
					onClick={() => setSortDir((d) => (d === "asc" ? "desc" : "asc"))}
				>
					Name {sortDir === "asc" ? "A-Z" : "Z-A"}
				</button>
			</div>

			{loading && <div className="text-sm text-slate-400">Loading tool catalog…</div>}
			{error && !loading && (
				<div className="text-sm text-yellow-400 bg-slate-800 border border-slate-700 rounded-lg p-3">
					Tool catalog unreachable: {error}. Is the backend (10991) running?
					<button className="ml-3 underline" onClick={() => window.location.reload()}>
						Retry
					</button>
				</div>
			)}
			{!loading && !error && filtered.length === 0 && (
				<div className="text-sm text-slate-500 bg-slate-800 border border-slate-700 rounded-lg p-6 text-center">
					No tools match. Clear the search or pick another annotation filter.
				</div>
			)}

			{!loading && !error && pageItems.length > 0 && (
				<div className="bg-slate-800 rounded-xl border border-slate-700 overflow-hidden" data-testid="tools-table">
					{pageItems.map((t) => {
						const badge = annotationBadge(t);
						return (
							<div key={t.name} className="px-4 py-3 border-b border-slate-700 last:border-0">
								<div className="flex items-center gap-3">
									<code className="font-mono text-sm text-cyan-300">{t.name}</code>
									<span className={`text-xs px-2 py-0.5 rounded ${badge.tone}`}>{badge.label}</span>
								</div>
								<div className="text-sm text-slate-300 mt-1">{t.description || "No description."}</div>
							</div>
						);
					})}
				</div>
			)}

			{pageCount > 1 && (
				<div className="flex items-center gap-3 mt-4" data-testid="tools-pagination">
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
