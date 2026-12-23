import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import BackendStatus from "./components/BackendStatus";
import FloatingChat from "./components/FloatingChat";
import { useZoom } from "./lib/use-zoom";
import Dashboard from "./pages/Dashboard";
import Demos from "./pages/Demos";
import Downloads from "./pages/Downloads";
import Help from "./pages/Help";
import Inbox from "./pages/Inbox";
import LLM from "./pages/LLM";
import Logging from "./pages/Logging";
import Models from "./pages/Models";
import Settings from "./pages/Settings";
import Simulations from "./pages/Simulations";
import Skills from "./pages/Skills";
import Tools from "./pages/Tools";

const navItems = [
	{ to: "/", label: "Dashboard", icon: "\u{1F3E0}" },
	{ to: "/inbox", label: "Inbox", icon: "📥" },
	{ to: "/simulations", label: "Simulations", icon: "\u{1F3AE}" },
	{ to: "/demos", label: "Demos", icon: "\u{1F9EA}" },
	{ to: "/models", label: "Worlds", icon: "\u{1F4E6}" },
	{ to: "/downloads", label: "Downloads", icon: "\u{2B07}\uFE0F" },
	{ to: "/tools", label: "Tools", icon: "🔧" },
	{ to: "/skills", label: "Skills", icon: "\u{1F4D6}" },
	{ to: "/logging", label: "Logging", icon: "\u{1F4CA}" },
	{ to: "/llm", label: "LLM", icon: "\u{1F916}" },
	{ to: "/settings", label: "Settings", icon: "\u2699\uFE0F" },
	{ to: "/help", label: "Help", icon: "\u{2753}" },
];

function Sidebar() {
	return (
		<nav className="w-56 min-h-screen bg-slate-900 border-r border-slate-700 p-4 flex flex-col" data-testid="sidebar">
			<div className="text-lg font-bold mb-6 px-2 text-cyan-400" data-testid="app-logo">
				Gazebo MCP
			</div>
			<div className="flex flex-col gap-1">
				{navItems.map((item) => (
					<NavLink
						key={item.to}
						to={item.to}
						end={item.to === "/"}
						className={({ isActive }) =>
							`flex items-center gap-3 px-3 py-2 rounded-lg text-sm transition-colors ${
								isActive ? "bg-cyan-800 text-cyan-100" : "text-slate-300 hover:bg-slate-800 hover:text-white"
							}`
						}
					>
						<span>{item.icon}</span>
						<span>{item.label}</span>
					</NavLink>
				))}
			</div>
		</nav>
	);
}

export default function App() {
	useZoom();
	return (
		<BrowserRouter>
			<div className="flex min-h-screen bg-slate-950" data-testid="app-shell">
				<Sidebar />
				<main className="flex-1 p-6 overflow-auto" data-testid="main-content">
					<BackendStatus />
					<Routes>
						<Route path="/" element={<Dashboard />} />
						<Route path="/inbox" element={<Inbox />} />
						<Route path="/simulations" element={<Simulations />} />
						<Route path="/demos" element={<Demos />} />
						<Route path="/models" element={<Models />} />
						<Route path="/downloads" element={<Downloads />} />
						<Route path="/tools" element={<Tools />} />
						<Route path="/skills" element={<Skills />} />
						<Route path="/logging" element={<Logging />} />
						<Route path="/llm" element={<LLM />} />
						<Route path="/settings" element={<Settings />} />
						<Route path="/help" element={<Help />} />
					</Routes>
				</main>
				<FloatingChat />
			</div>
		</BrowserRouter>
	);
}
