import React, { useEffect, useState } from "react";
import {
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Upload,
  FilePlus2,
  History,
  BarChart3,
  CheckCircle2,
  XCircle,
  Loader2,
  Database,
  Link2,
} from "lucide-react";

const MODULE_META = {
  O: { name: "OCR Consistency", weight: "15%" },
  C: { name: "Multi-Doc Consistency", weight: "20%" },
  I: { name: "Trusted Issuer", weight: "20%" },
  Q: { name: "QR Validation", weight: "15%" },
  B: { name: "Blockchain Integrity", weight: "15%" },
  A: { name: "AI Fraud / ELA", weight: "15%" },
};

function decisionStyle(decision) {
  if (decision === "VERIFIED") {
    return "bg-emerald-50 text-emerald-800 border-emerald-200";
  }
  if (decision === "MANUAL REVIEW") {
    return "bg-amber-50 text-amber-800 border-amber-200";
  }
  return "bg-rose-50 text-rose-800 border-rose-200";
}

function decisionIcon(decision) {
  if (decision === "VERIFIED") return <ShieldCheck className="w-5 h-5 text-emerald-600" />;
  if (decision === "MANUAL REVIEW") return <AlertTriangle className="w-5 h-5 text-amber-600" />;
  return <ShieldAlert className="w-5 h-5 text-rose-600" />;
}

export default function App() {
  const [activeTab, setActiveTab] = useState("upload");
  const [files, setFiles] = useState([]);
  const [packetLabel, setPacketLabel] = useState("Candidate Verification Packet");
  const [isDragging, setIsDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [issuers, setIssuers] = useState([]);
  const [samplePackets, setSamplePackets] = useState([]);
  const [health, setHealth] = useState(null);

  // Register document form state
  const [regForm, setRegForm] = useState({
    certificate_number: "",
    registration_number: "",
    name: "",
    date_of_birth: "",
    institution: "",
    qualification: "",
    document_type: "Academic",
    issue_date: "",
    expiry_date: "",
    status: "Valid",
    issuer_available: true,
  });
  const [regFile, setRegFile] = useState(null);
  const [regResult, setRegResult] = useState(null);

  const fetchHealth = async () => {
    try {
      const res = await fetch("/api/health");
      if (res.ok) setHealth(await res.json());
    } catch {
      setHealth(null);
    }
  };

  const fetchAuditLogs = async () => {
    try {
      const res = await fetch("/api/audit-logs");
      if (res.ok) setAuditLogs(await res.json());
    } catch {
      // ignore if backend not started yet
    }
  };

  const fetchIssuers = async () => {
    try {
      const res = await fetch("/api/issuers");
      if (res.ok) setIssuers(await res.json());
    } catch {
      // ignore
    }
  };

  const fetchSamplePackets = async () => {
    try {
      const res = await fetch("/api/sample-packets");
      if (res.ok) setSamplePackets(await res.json());
    } catch {
      // ignore
    }
  };

  const runSamplePacket = async (name) => {
    setError("");
    setLoading(true);
    setStatusMsg(`Running sample packet '${name}'...`);
    try {
      const res = await fetch(`/api/verify-sample/${name}`, { method: "POST" });
      if (!res.ok) throw new Error("Sample verification failed.");
      setResult(await res.json());
      setActiveTab("results");
      fetchAuditLogs();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setStatusMsg("");
    }
  };

  const openAuditDetail = async (packetId) => {
    setError("");
    try {
      const res = await fetch(`/api/audit-logs/${packetId}`);
      if (!res.ok) throw new Error("Could not load audit detail.");
      setResult(await res.json());
      setActiveTab("results");
    } catch (err) {
      setError(err.message);
    }
  };

  const updateIssuer = async (issuerId, patch) => {
    setError("");
    try {
      const res = await fetch(`/api/issuers/${issuerId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      });
      if (!res.ok) throw new Error("Failed to update issuer.");
      fetchIssuers();
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    fetchHealth();
    fetchAuditLogs();
    fetchIssuers();
    fetchSamplePackets();
  }, []);

  const handleFileAdd = (fileList) => {
    const allowed = Array.from(fileList).filter((f) =>
      /\.(pdf|png|jpe?g)$/i.test(f.name)
    );
    setFiles((prev) => [...prev, ...allowed]);
  };

  const handleVerifyPacket = async (e) => {
    e.preventDefault();
    if (files.length === 0) {
      setError("Please select at least one PDF, PNG, or JPG document.");
      return;
    }
    setError("");
    setLoading(true);
    setStatusMsg("Running 6-module verification pipeline (Preprocessing → OCR → Consistency → Issuer/QR → ELA → Blockchain)...");

    try {
      const formData = new FormData();
      formData.append("packet_label", packetLabel);
      files.forEach((f) => formData.append("files", f));

      const res = await fetch("/api/verify-packet", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Verification request failed.");
      }
      const data = await res.json();
      setResult(data);
      setActiveTab("results");
      fetchAuditLogs();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
      setStatusMsg("");
    }
  };

  const handleRegisterDocument = async (e) => {
    e.preventDefault();
    setError("");
    setRegResult(null);
    setLoading(true);
    try {
      const formData = new FormData();
      Object.entries(regForm).forEach(([k, v]) => formData.append(k, String(v)));
      if (regFile) formData.append("file", regFile);

      const res = await fetch("/api/register-document", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to register document.");
      }
      setRegResult(await res.json());
      fetchHealth();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navbar */}
      <header className="bg-slate-900 text-white sticky top-0 z-20 shadow-sm">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-white/10 border border-white/15 text-white flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-emerald-400" />
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight text-white">
                VeriChain AI
              </h1>
              <p className="text-[11px] text-slate-400">
                Enterprise Multi-Document Verification Platform
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 text-xs">
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/10 border border-white/15 text-slate-200">
              <span
                className={`w-2 h-2 rounded-full ${
                  health?.blockchain?.valid ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {health?.blockchain?.valid
                ? `Ledger Active · ${health.blockchain.block_count} blocks`
                : "Connecting…"}
            </span>
          </div>
        </div>
      </header>

      {/* Navigation Tabs */}
      <div className="bg-white border-b border-slate-200/80 shadow-[0_1px_2px_rgba(15,23,42,0.03)]">
        <div className="max-w-7xl mx-auto px-6 py-2 flex flex-wrap gap-1">
          {[
            { id: "upload", label: "Verify Packet", icon: Upload },
            { id: "results", label: "Results Dashboard", icon: BarChart3 },
            { id: "register", label: "Issue / Register", icon: FilePlus2 },
            { id: "issuers", label: "Trusted Issuers", icon: Database },
            { id: "audit", label: "Audit Logs", icon: History },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                  active
                    ? "bg-slate-900 text-white shadow-sm"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-100"
                }`}
              >
                <Icon className="w-4 h-4" />
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      <main className="max-w-7xl mx-auto px-6 py-8">
        {error && (
          <div className="mb-6 p-4 rounded-lg border border-rose-200 bg-rose-50 text-rose-800 text-sm flex items-center gap-2">
            <XCircle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* TAB 1: UPLOAD PACKET */}
        {activeTab === "upload" && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              {[
                { step: "01", title: "Preprocess", desc: "300 DPI · Deskew" },
                { step: "02", title: "AI OCR", desc: "Gemini · OpenAI · Groq" },
                { step: "03", title: "Consistency", desc: "Fuzzy Cross-Check" },
                { step: "04", title: "Issuer & QR", desc: "W3C VC · Gov QR" },
                { step: "05", title: "Fraud / ELA", desc: "Tamper Heatmap" },
                { step: "06", title: "Blockchain", desc: "SHA-256 · pHash" },
              ].map((s) => (
                <div
                  key={s.step}
                  className="bg-white border border-slate-200 rounded-xl px-3.5 py-3 shadow-sm"
                >
                  <div className="text-[10px] font-semibold tracking-wider text-slate-400">
                    STAGE {s.step}
                  </div>
                  <div className="text-sm font-semibold text-slate-900 mt-0.5">
                    {s.title}
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">{s.desc}</div>
                </div>
              ))}
            </div>

          <div className="bg-white border border-slate-200 rounded-2xl p-7 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900 mb-1">
              Upload Document Packet
            </h2>
            <p className="text-sm text-slate-500 mb-6">
              Upload 1 or more related documents (e.g., Degree Certificate, Marksheet, ID Proof) as a single packet for 6-layer AI + Blockchain verification.
            </p>

            <form onSubmit={handleVerifyPacket} className="space-y-5">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1.5">
                  Packet Label
                </label>
                <input
                  type="text"
                  value={packetLabel}
                  onChange={(e) => setPacketLabel(e.target.value)}
                  className="w-full max-w-md px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-slate-900/10 focus:border-slate-900"
                  placeholder="e.g., Aarav Sharma — Academic Packet"
                />
              </div>

              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setIsDragging(false);
                  handleFileAdd(e.dataTransfer.files);
                }}
                className={`border-2 border-dashed rounded-xl p-10 text-center transition-colors ${
                  isDragging
                    ? "border-slate-900 bg-slate-50"
                    : "border-slate-300 hover:border-slate-400"
                }`}
              >
                <Upload className="w-8 h-8 mx-auto text-slate-400 mb-3" />
                <p className="text-sm font-medium text-slate-700">
                  Drag and drop PDF, PNG, or JPG files here
                </p>
                <p className="text-xs text-slate-500 mt-1 mb-4">
                  Multiple documents can be uploaded together as one packet
                </p>
                <label className="inline-flex items-center px-4 py-2 rounded-lg bg-slate-900 text-white text-sm font-medium cursor-pointer hover:bg-slate-800">
                  Browse Files
                  <input
                    type="file"
                    multiple
                    accept=".pdf,.png,.jpg,.jpeg"
                    className="hidden"
                    onChange={(e) => handleFileAdd(e.target.files)}
                  />
                </label>
              </div>

              {files.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Selected Files ({files.length})
                  </h3>
                  <ul className="divide-y divide-slate-200 border border-slate-200 rounded-lg">
                    {files.map((f, idx) => (
                      <li
                        key={`${f.name}-${idx}`}
                        className="px-4 py-2.5 flex items-center justify-between text-sm"
                      >
                        <span className="font-medium text-slate-800">{f.name}</span>
                        <button
                          type="button"
                          onClick={() =>
                            setFiles((prev) => prev.filter((_, i) => i !== idx))
                          }
                          className="text-xs text-rose-600 hover:text-rose-800"
                        >
                          Remove
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex items-center gap-4">
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
                >
                  {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                  {loading ? "Verifying Packet..." : "Run Verification Pipeline"}
                </button>
                {statusMsg && (
                  <span className="text-xs text-slate-500">{statusMsg}</span>
                )}
              </div>
            </form>

            {samplePackets.length > 0 && (
              <div className="mt-6 pt-5 border-t border-slate-200">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-3">
                  Quick Test — Sample Packets
                </h3>
                <div className="flex flex-wrap gap-2">
                  {samplePackets.map((sp) => (
                    <button
                      key={sp.name}
                      type="button"
                      disabled={loading}
                      onClick={() => runSamplePacket(sp.name)}
                      className="px-3.5 py-2 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-medium text-slate-800 disabled:opacity-50"
                    >
                      Run {sp.name} ({sp.files.length} files)
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
          </div>
        )}

        {/* TAB 2: RESULTS DASHBOARD */}
        {activeTab === "results" && (
          <div className="space-y-6">
            {!result ? (
              <div className="bg-white border border-slate-200 rounded-xl p-12 text-center">
                <BarChart3 className="w-8 h-8 mx-auto text-slate-400 mb-3" />
                <p className="text-sm text-slate-600">
                  No verification result yet. Upload a document packet in the Verify Packet tab to view the full report.
                </p>
              </div>
            ) : (
              <>
                {/* Summary Row */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
                    <div className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-2">
                      Overall Decision
                    </div>
                    <div
                      className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border text-sm font-semibold ${decisionStyle(
                        result.scoring.decision
                      )}`}
                    >
                      {decisionIcon(result.scoring.decision)}
                      {result.scoring.decision}
                    </div>
                    <div className="mt-3 text-xs text-slate-500">
                      Packet: <span className="font-mono text-slate-700">{result.packet_id}</span>
                    </div>
                    <div className="text-xs text-slate-500 mt-1">
                      Audit Status:{" "}
                      <span className="font-medium text-slate-800">
                        {result.scoring.audit_status}
                      </span>
                    </div>
                    <a
                      href={`/api/audit-logs/${result.packet_id}/pdf`}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-3 inline-flex items-center px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 text-xs font-medium text-slate-800"
                    >
                      Download PDF Report
                    </a>
                  </div>

                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
                    <div className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-1">
                      Trust Score (TS)
                    </div>
                    <div className="text-3xl font-bold text-slate-900">
                      {result.scoring.trust_score}
                      <span className="text-base font-normal text-slate-400"> / 100</span>
                    </div>
                    <div className="mt-3 h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          result.scoring.trust_score >= 80
                            ? "bg-emerald-600"
                            : result.scoring.trust_score >= 50
                            ? "bg-amber-500"
                            : "bg-rose-600"
                        }`}
                        style={{ width: `${Math.min(100, result.scoring.trust_score)}%` }}
                      />
                    </div>
                  </div>

                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
                    <div className="text-xs font-medium text-slate-500 uppercase tracking-wider mb-1">
                      Risk Score (RS)
                    </div>
                    <div className="text-3xl font-bold text-slate-900">
                      {result.scoring.risk_score}
                      <span className="text-base font-normal text-slate-400"> / 100</span>
                    </div>
                    <div className="mt-3 text-xs text-slate-500">
                      Blockchain:{" "}
                      <span className="font-mono font-medium text-slate-800">
                        {result.blockchain_status}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Module Breakdown */}
                <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
                  <h3 className="text-sm font-semibold text-slate-900 mb-4">
                    6-Module Verification Breakdown
                  </h3>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {Object.entries(MODULE_META).map(([key, meta]) => {
                      const val = result.module_scores[key];
                      const pct = val === null ? null : Math.round(val * 100);
                      const wUsed = result.scoring.weights_used[key];
                      return (
                        <div key={key} className="p-3.5 rounded-lg border border-slate-200">
                          <div className="flex items-center justify-between text-sm mb-1.5">
                            <span className="font-medium text-slate-800">
                              {key}: {meta.name}
                            </span>
                            <span className="text-xs text-slate-500">
                              weight {(wUsed * 100).toFixed(1)}%
                            </span>
                          </div>
                          <div className="flex items-center gap-3">
                            <div className="flex-1 h-2 rounded-full bg-slate-100 overflow-hidden">
                              <div
                                className={`h-full rounded-full ${
                                  pct === null
                                    ? "bg-slate-300"
                                    : pct >= 80
                                    ? "bg-emerald-600"
                                    : pct >= 50
                                    ? "bg-amber-500"
                                    : "bg-rose-600"
                                }`}
                                style={{ width: pct === null ? "100%" : `${pct}%` }}
                              />
                            </div>
                            <span className="text-xs font-mono font-semibold w-14 text-right text-slate-700">
                              {pct === null ? "N/A" : `${val.toFixed(2)}`}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Flag Reasons */}
                {result.flag_reasons.length > 0 && (
                  <div className="bg-amber-50 border border-amber-200 rounded-xl p-5">
                    <h3 className="text-sm font-semibold text-amber-900 mb-2">
                      Flag Reasons & Audit Notes
                    </h3>
                    <ul className="list-disc pl-5 space-y-1 text-xs text-amber-900">
                      {result.flag_reasons.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Cross-Document Comparison Table */}
                {result.consistency?.comparisons?.length > 0 && (
                  <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm overflow-x-auto">
                    <h3 className="text-sm font-semibold text-slate-900 mb-4">
                      Extracted Fields Comparison
                    </h3>
                    <table className="w-full text-sm text-left border-collapse">
                      <thead>
                        <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                          <th className="py-2 pr-4">Field</th>
                          {result.documents.map((d) => (
                            <th key={d.filename} className="py-2 pr-4">
                              {d.filename}
                            </th>
                          ))}
                          <th className="py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {result.consistency.comparisons.map((row) => (
                          <tr
                            key={row.field}
                            className={row.mismatch ? "bg-rose-50/70" : ""}
                          >
                            <td className="py-2.5 pr-4 font-medium text-slate-800">
                              {row.field}
                            </td>
                            {row.values.map((v) => (
                              <td
                                key={v.document}
                                className={`py-2.5 pr-4 ${
                                  row.mismatch
                                    ? "text-rose-700 font-medium"
                                    : "text-slate-600"
                                }`}
                              >
                                {v.value || "—"}
                              </td>
                            ))}
                            <td className="py-2.5 text-xs">
                              {row.mismatch ? (
                                <span className="text-rose-700 font-semibold">
                                  Mismatch
                                </span>
                              ) : (
                                <span className="text-emerald-700 font-medium">
                                  OK
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* ELA Heatmap Previews */}
                <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
                  <h3 className="text-sm font-semibold text-slate-900 mb-4">
                    Document & ELA Tamper Heatmap Preview
                  </h3>
                  <div className="space-y-6">
                    {result.documents.map((doc) => (
                      <div
                        key={doc.filename}
                        className="border border-slate-200 rounded-lg p-4"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                          <span className="font-medium text-sm text-slate-900">
                            {doc.filename}
                          </span>
                          <span className="text-xs font-mono text-slate-500">
                            SHA-256: {doc.blockchain.sha256_hash.slice(0, 16)}… |
                            Issuer: {doc.issuer.status} | QR: {doc.qr.status}
                          </span>
                        </div>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                          <div>
                            <div className="text-xs text-slate-500 mb-1">Original</div>
                            <img
                              src={doc.original_url}
                              alt={doc.filename}
                              className="w-full rounded border border-slate-200 bg-slate-50"
                            />
                          </div>
                          <div>
                            <div className="text-xs text-slate-500 mb-1">
                              ELA Heatmap (mean={doc.fraud.ela.mean_error}, std=
                              {doc.fraud.ela.std_error})
                            </div>
                            <img
                              src={doc.heatmap_url}
                              alt={`${doc.filename} ELA`}
                              className="w-full rounded border border-slate-200 bg-slate-900"
                            />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 3: REGISTER DOCUMENT */}
        {activeTab === "register" && (
          <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900 mb-1">
              Issue / Register Genuine Document
            </h2>
            <p className="text-sm text-slate-500 mb-6">
              Add a genuine record to the PostgreSQL trusted issuer store and anchor its SHA-256 / pHash on the tamper-evident blockchain ledger.
            </p>

            <form
              onSubmit={handleRegisterDocument}
              className="grid grid-cols-1 md:grid-cols-2 gap-4"
            >
              {[
                { key: "certificate_number", label: "Certificate Number *" },
                { key: "registration_number", label: "Registration Number" },
                { key: "name", label: "Candidate Name *" },
                { key: "date_of_birth", label: "Date of Birth" },
                { key: "institution", label: "Institution *" },
                { key: "qualification", label: "Qualification / Title *" },
                { key: "issue_date", label: "Issue Date" },
                { key: "expiry_date", label: "Expiry Date" },
              ].map((field) => (
                <div key={field.key}>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    {field.label}
                  </label>
                  <input
                    required={field.label.includes("*")}
                    value={regForm[field.key]}
                    onChange={(e) =>
                      setRegForm((prev) => ({
                        ...prev,
                        [field.key]: e.target.value,
                      }))
                    }
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:outline-none focus:border-slate-900"
                  />
                </div>
              ))}

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Document Type
                </label>
                <select
                  value={regForm.document_type}
                  onChange={(e) =>
                    setRegForm((prev) => ({
                      ...prev,
                      document_type: e.target.value,
                    }))
                  }
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                >
                  <option value="Academic">Academic</option>
                  <option value="ID">ID</option>
                  <option value="Employment">Employment</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Issuer Status
                </label>
                <select
                  value={regForm.status}
                  onChange={(e) =>
                    setRegForm((prev) => ({ ...prev, status: e.target.value }))
                  }
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                >
                  <option value="Valid">Valid</option>
                  <option value="Expired">Expired</option>
                  <option value="Revoked">Revoked</option>
                </select>
              </div>

              <div className="md:col-span-2">
                <label className="block text-xs font-medium text-slate-700 mb-1">
                  Attach Original Document (optional, computes exact SHA-256 & pHash)
                </label>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg"
                  onChange={(e) => setRegFile(e.target.files?.[0] || null)}
                  className="text-sm text-slate-600"
                />
              </div>

              <div className="md:col-span-2 pt-2">
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
                >
                  {loading && <Loader2 className="w-4 h-4 animate-spin" />}
                  Register on DB & Blockchain
                </button>
              </div>
            </form>

            {regResult && (
              <div className="mt-6 p-4 rounded-lg border border-emerald-200 bg-emerald-50 text-emerald-900 text-sm space-y-1">
                <div className="flex items-center gap-2 font-semibold">
                  <CheckCircle2 className="w-4 h-4" />
                  {regResult.message}
                </div>
                <div className="font-mono text-xs">
                  Block #{regResult.block.index} | SHA-256: {regResult.sha256_hash}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 5: TRUSTED ISSUERS */}
        {activeTab === "issuers" && (
          <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Database className="w-4 h-4 text-slate-500" />
                <h2 className="text-lg font-semibold text-slate-900">
                  Trusted Issuer Store
                </h2>
              </div>
              <button
                onClick={fetchIssuers}
                className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50"
              >
                Refresh
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Cert #</th>
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Endpoint Online</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {issuers.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                        {r.certificate_number}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-800">{r.name}</td>
                      <td className="py-2.5 pr-4 text-slate-600">{r.document_type}</td>
                      <td className="py-2.5 pr-4">
                        <select
                          value={r.status}
                          onChange={(e) => updateIssuer(r.id, { status: e.target.value })}
                          className="text-xs border border-slate-300 rounded px-2 py-1"
                        >
                          <option value="Valid">Valid</option>
                          <option value="Expired">Expired</option>
                          <option value="Revoked">Revoked</option>
                        </select>
                      </td>
                      <td className="py-2.5">
                        <button
                          onClick={() =>
                            updateIssuer(r.id, { issuer_available: !r.issuer_available })
                          }
                          className={`text-xs px-2.5 py-1 rounded border font-medium ${
                            r.issuer_available
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : "bg-amber-50 text-amber-800 border-amber-200"
                          }`}
                        >
                          {r.issuer_available ? "Online" : "Offline (Unavailable)"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 4: AUDIT LOGS */}
        {activeTab === "audit" && (
          <div className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Database className="w-4 h-4 text-slate-500" />
                <h2 className="text-lg font-semibold text-slate-900">
                  Verification Audit Logs
                </h2>
              </div>
              <button
                onClick={fetchAuditLogs}
                className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50"
              >
                Refresh
              </button>
            </div>

            {auditLogs.length === 0 ? (
              <p className="text-sm text-slate-500 py-8 text-center">
                No audit logs found yet. Verify a packet or ensure PostgreSQL is running.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Packet ID</th>
                      <th className="py-2 pr-4">Label</th>
                      <th className="py-2 pr-4">Docs</th>
                      <th className="py-2 pr-4">Trust Score</th>
                      <th className="py-2 pr-4">Decision</th>
                      <th className="py-2 pr-4">Audit Status</th>
                      <th className="py-2">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {auditLogs.map((log) => (
                      <tr
                        key={log.packet_id}
                        onClick={() => openAuditDetail(log.packet_id)}
                        className="cursor-pointer hover:bg-slate-50"
                      >
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                          {log.packet_id}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-800">
                          {log.packet_label}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-600">
                          {log.document_count}
                        </td>
                        <td className="py-2.5 pr-4 font-semibold text-slate-900">
                          {log.trust_score}
                        </td>
                        <td className="py-2.5 pr-4">
                          <span
                            className={`inline-block px-2 py-0.5 rounded border text-xs font-medium ${decisionStyle(
                              log.decision
                            )}`}
                          >
                            {log.decision}
                          </span>
                        </td>
                        <td className="py-2.5 pr-4 text-xs text-slate-600">
                          {log.audit_status}
                        </td>
                        <td className="py-2.5 text-xs text-slate-500">
                          {log.created_at
                            ? new Date(log.created_at).toLocaleString()
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
