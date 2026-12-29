"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import {
  X,
  TrendingUp,
  Award,
  Clock,
  Sparkles,
  Send,
  CheckCircle2,
  ArrowLeft,
  Upload,
  FileCheck,
  Download,
  BookOpen,
} from "lucide-react";
import { AcademicMarkdown } from "./AcademicMarkdown";
import { useAuth } from "@/lib/AuthContext";
import { API_URL } from "@/lib/api";

interface PastPaperModalProps {
  unitCode: string;
  isOpen?: boolean;
  onClose?: () => void;
  isPage?: boolean;
}

interface PaperSolutionData {
  unit_code: string;
  unit_name: string;
  topic: string;
  question: string;
  model_answer: string;
  marking_rubric: { marks: string; criterion: string }[];
  common_pitfalls: string;
  citations: { document_title: string; page_number: number }[];
}

export const PastPaperModal: React.FC<PastPaperModalProps> = ({
  unitCode,
  isOpen = false,
  onClose,
  isPage = false,
}) => {
  const { session } = useAuth();
  const [activeTab, setActiveTab] = useState<"trend" | "solve" | "mock">("trend");
  const [questionInput, setQuestionInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  // Uploaded Past Paper Solution & PDF State
  const [attachedPaper, setAttachedPaper] = useState<{
    name: string;
    type: string;
    base64: string;
  } | null>(null);
  const [paperNotes, setPaperNotes] = useState("");
  const [paperSolution, setPaperSolution] = useState<PaperSolutionData | null>(null);
  const [paperPdfBase64, setPaperPdfBase64] = useState<string | null>(null);
  const [paperError, setPaperError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Mock Exam States
  const [mockExamId, setMockExamId] = useState<string | null>(null);
  const [mockPaper, setMockPaper] = useState<string | null>(null);
  const [studentSubmission, setStudentSubmission] = useState("");
  const [evaluationResult, setEvaluationResult] = useState<string | null>(null);

  const isEffectivelyOpen = isPage || isOpen;
  if (!isEffectivelyOpen) return null;

  const authHeaders = (): Record<string, string> => {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (session?.access_token) headers["Authorization"] = `Bearer ${session.access_token}`;
    return headers;
  };

  const handlePaperFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setPaperError("Upload a PDF past paper. Scanned pages inside PDFs are supported.");
      e.target.value = "";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setAttachedPaper({
        name: file.name,
        type: file.type || "application/octet-stream",
        base64: reader.result as string,
      });
      setPaperError(null);
    };
    reader.readAsDataURL(file);
  };

  const handleSolveUploadedPaper = async () => {
    if (!attachedPaper && !paperNotes.trim()) {
      setPaperError("Upload a past paper file or enter questions to solve.");
      return;
    }
    setIsLoading(true);
    setPaperError(null);
    setPaperSolution(null);
    setPaperPdfBase64(null);
    try {
      if (attachedPaper) {
        const formData = new FormData();
        formData.append("unit_code", unitCode);
        const uploadedFile = await fetch(attachedPaper.base64).then((response) => response.blob());
        formData.append("file", uploadedFile, attachedPaper.name);

        const response = await fetch(`${API_URL}/api/v1/exams/solve-paper`, {
          method: "POST",
          headers: session?.access_token
            ? { Authorization: `Bearer ${session.access_token}` }
            : undefined,
          body: formData,
        });
        if (!response.ok) {
          const data = await response.json().catch(() => ({}));
          throw new Error(data.detail || `Failed to solve past paper (HTTP ${response.status})`);
        }

        const pdfBlob = await response.blob();
        const dataUrl = await new Promise<string>((resolve, reject) => {
          const pdfReader = new FileReader();
          pdfReader.onload = () => {
            if (typeof pdfReader.result === "string") resolve(pdfReader.result);
            else reject(new Error("Could not read the generated marking scheme."));
          };
          pdfReader.onerror = () => reject(new Error("Could not read the generated marking scheme."));
          pdfReader.readAsDataURL(pdfBlob);
        });
        setPaperPdfBase64(dataUrl.split(",", 2)[1] || null);
        return;
      }

      const res = await fetch(`${API_URL}/api/revision-qa/generate`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          unit_code: unitCode,
          question: paperNotes.trim(),
          topic: "Past Paper Solution",
          target_marks: 20,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Failed to solve past paper (HTTP ${res.status})`);
      }
      if (data.qa_data) {
        setPaperSolution(data.qa_data);
        setPaperPdfBase64(data.pdf_base64 || null);
      }
    } catch (e: unknown) {
      setPaperError(e instanceof Error ? e.message : "Could not process the uploaded past paper.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleDownloadPaperPdf = () => {
    if (!paperPdfBase64) return;
    const byteCharacters = atob(paperPdfBase64);
    const byteNumbers = new Array(byteCharacters.length);
    for (let i = 0; i < byteCharacters.length; i++) {
      byteNumbers[i] = byteCharacters.charCodeAt(i);
    }
    const blob = new Blob([new Uint8Array(byteNumbers)], { type: "application/pdf" });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `EduRAG_${unitCode.replace(/\s+/g, "_")}_Past_Paper_Marking_Scheme.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
  };

  const handleAnalyzeTrends = async () => {
    setIsLoading(true);
    setResult(null);
    try {
      const res = await fetch(`${API_URL}/api/past-papers/analyze`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ unit_code: unitCode }),
      });
      const data = await res.json();
      setResult(data.analysis || data.detail || "No analysis available.");
    } catch {
      setResult("Error generating exam trend analysis.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSolveQuestion = async () => {
    if (!questionInput.trim()) return;
    setIsLoading(true);
    setResult(null);
    try {
      const res = await fetch(`${API_URL}/api/past-papers/solve`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ unit_code: unitCode, question: questionInput, marks: 15 }),
      });
      const data = await res.json();
      setResult(data.model_answer || data.detail || "No answer generated.");
    } catch {
      setResult("Error drafting model answer.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleGenerateMockExam = async () => {
    setIsLoading(true);
    setMockPaper(null);
    setEvaluationResult(null);
    try {
      const res = await fetch(`${API_URL}/api/mock-exams/generate`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ unit_code: unitCode, difficulty: "University Standard Final" }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Server responded with HTTP ${res.status}`);
      }
      if (data.exam) {
        setMockExamId(data.exam._id);
        let paper = data.exam.paper_markdown;
        if (!paper && data.exam.exam_data) {
          const ed = data.exam.exam_data;
          paper = `# ${ed.unit_code}: ${ed.unit_name || "Final Examination"}\n\n`;
          paper += `**Academic Year:** ${ed.academic_year || "2026/2027"} | **Time Allowed:** ${ed.time_allowed || "2 HOURS"}\n\n`;
          paper += `> **Instructions:** ${ed.instructions || "Answer Question ONE (Compulsory - 30 Marks) and any other TWO questions (20 Marks each)."}\n\n---\n\n`;
          if (Array.isArray(ed.questions)) {
            ed.questions.forEach((q: any) => {
              paper += `### ${q.question_number} ${q.is_compulsory ? "(COMPULSORY — 30 MARKS)" : `(${q.total_marks || 20} MARKS)`}\n\n`;
              if (q.stem) paper += `*${q.stem}*\n\n`;
              if (Array.isArray(q.sub_questions)) {
                q.sub_questions.forEach((sq: any) => {
                  paper += `**${sq.label}** ${sq.text} *[${sq.marks} Marks]*\n\n`;
                });
              }
              paper += `---\n\n`;
            });
          }
        }
        setMockPaper(paper || "No examination paper could be formatted.");
      }
    } catch (e: unknown) {
      setMockPaper(
        e instanceof Error
          ? e.message
          : "Error generating examination paper. Please try again."
      );
    } finally {
      setIsLoading(false);
    }
  };

  const handleEvaluateMockExam = async () => {
    if (!mockExamId || !studentSubmission.trim()) return;
    setIsLoading(true);
    try {
      const res = await fetch(`${API_URL}/api/mock-exams/evaluate`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ exam_id: mockExamId, student_submission: studentSubmission }),
      });
      const data = await res.json();
      setEvaluationResult(data.evaluation || "Evaluation complete.");
    } catch {
      setEvaluationResult("Error submitting examination for grading.");
    } finally {
      setIsLoading(false);
    }
  };

  const innerContent = (
    <div
      className={`flex flex-col rounded-2xl border border-slate-800 bg-[#0c111d] shadow-2xl overflow-hidden ${
        isPage ? "w-full max-w-7xl mx-auto min-h-[88vh]" : "h-[88vh] w-full max-w-4xl"
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800 bg-[#0a0f1b] px-4 sm:px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-600/20 text-emerald-400 border border-emerald-500/30 shrink-0">
            <Award className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm sm:text-base font-bold text-white tracking-tight">
              Past Papers & Exam Revision Suite •{" "}
              <span className="text-emerald-400 font-mono">{unitCode}</span>
            </h2>
            <p className="text-xs text-slate-400">
              Upload past papers for course-grounded marking schemes, trend analysis & timed practice
            </p>
          </div>
        </div>
        {onClose && !isPage && (
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-800 p-2 text-slate-400 hover:bg-slate-800 hover:text-white transition"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {/* Tab Controls */}
      <div className="flex flex-wrap border-b border-slate-800/80 bg-[#080d17] px-4 sm:px-6">
        <button
          onClick={() => {
            setActiveTab("trend");
            setResult(null);
          }}
          className={`flex items-center gap-2 border-b-2 py-3 px-3 sm:px-4 text-xs font-bold transition ${
            activeTab === "trend"
              ? "border-emerald-500 text-emerald-400"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <TrendingUp className="h-4 w-4" />
          <span>Past-paper themes &amp; upload</span>
        </button>
        <button
          onClick={() => {
            setActiveTab("solve");
            setResult(null);
          }}
          className={`flex items-center gap-2 border-b-2 py-3 px-3 sm:px-4 text-xs font-bold transition ${
            activeTab === "solve"
              ? "border-emerald-500 text-emerald-400"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <Award className="h-4 w-4" />
          <span>Lecturer Marking Rubric</span>
        </button>
        <button
          onClick={() => {
            setActiveTab("mock");
            setResult(null);
          }}
          className={`flex items-center gap-2 border-b-2 py-3 px-3 sm:px-4 text-xs font-bold transition ${
            activeTab === "mock"
              ? "border-emerald-500 text-emerald-400"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <Clock className="h-4 w-4" />
          <span>Timed Mock Exam Simulator</span>
        </button>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5">
        {activeTab === "trend" && (
          <div className="space-y-5">
            {/* Upload Past Paper & Downloadable Marking Scheme */}
            <div className="rounded-2xl border border-emerald-500/25 bg-[#0a131c] p-4 sm:p-5 space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <p className="font-bold text-emerald-300 text-sm">
                    Upload Past Exam Paper for Course-Grounded Solution &amp; Marking Scheme
                  </p>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Upload a past paper PDF, including scanned papers. Solutions reference your{" "}
                    <strong>{unitCode}</strong> course materials and export as a downloadable PDF.
                  </p>
                </div>
                {paperPdfBase64 && (
                  <button
                    type="button"
                    onClick={handleDownloadPaperPdf}
                    className="inline-flex items-center gap-2 self-start rounded-xl bg-emerald-600 hover:bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-white transition shrink-0"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Download Marking Scheme PDF</span>
                  </button>
                )}
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                onChange={handlePaperFileChange}
                className="hidden"
              />

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {attachedPaper ? (
                  <div className="flex items-center justify-between rounded-xl border border-emerald-500/40 bg-emerald-950/30 px-3.5 py-2.5 text-xs text-emerald-200">
                    <span className="flex items-center gap-2 truncate">
                      <FileCheck className="h-4 w-4 text-emerald-400 shrink-0" />
                      <span className="truncate">{attachedPaper.name}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setAttachedPaper(null);
                        if (fileInputRef.current) fileInputRef.current.value = "";
                      }}
                      className="text-slate-400 hover:text-white ml-2"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-slate-700 bg-slate-900/60 hover:border-emerald-500/60 py-2.5 px-3 text-xs font-semibold text-slate-300 transition"
                  >
                    <Upload className="h-4 w-4 text-emerald-400" />
                    <span>Upload Past Paper PDF (scanned pages supported)</span>
                  </button>
                )}

                <input
                  type="text"
                  value={paperNotes}
                  onChange={(e) => setPaperNotes(e.target.value)}
                  placeholder={attachedPaper ? "Uploaded PDF will be solved question-by-question" : "Enter a question to solve"}
                  disabled={Boolean(attachedPaper)}
                  className="rounded-xl border border-slate-800 bg-[#090d16] px-3.5 py-2.5 text-xs text-slate-200 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              {paperError && (
                <p className="text-xs text-rose-400">{paperError}</p>
              )}

              <button
                type="button"
                onClick={handleSolveUploadedPaper}
                disabled={isLoading || (!attachedPaper && !paperNotes.trim())}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                <span>{isLoading ? "Solving Past Paper..." : "Solve with Course Materials & Marking Scheme"}</span>
              </button>

              {paperPdfBase64 && !paperSolution && (
                <p className="text-xs text-emerald-300">
                  Complete question-by-question answers are ready in the downloadable PDF.
                </p>
              )}

              {paperSolution && (
                <div className="mt-4 space-y-4 rounded-2xl border border-slate-800 bg-[#090d16] p-4 sm:p-5">
                  <div className="border-b border-slate-800 pb-3">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400">
                      Model Solution &amp; Marking Scheme
                    </span>
                    <h3 className="mt-1 text-sm font-bold text-white">{paperSolution.topic}</h3>
                  </div>

                  <AcademicMarkdown content={paperSolution.model_answer} variant="dark" />

                  {Array.isArray(paperSolution.marking_rubric) && paperSolution.marking_rubric.length > 0 && (
                    <div className="rounded-xl border border-slate-800 bg-[#0c1220] p-4 space-y-2">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-amber-300">
                        Marking Scheme Breakdown
                      </h4>
                      <ul className="space-y-1.5 text-xs text-slate-300">
                        {paperSolution.marking_rubric.map((r, i) => (
                          <li key={i} className="flex items-start gap-1.5">
                            <strong className="text-emerald-300 shrink-0">{r.marks}:</strong>
                            <div className="flex-1">
                              <AcademicMarkdown content={r.criterion} variant="dark" />
                            </div>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {Array.isArray(paperSolution.citations) && paperSolution.citations.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                      <BookOpen className="h-3.5 w-3.5 text-emerald-400" />
                      <span>Course References:</span>
                      {paperSolution.citations.map((c, i) => (
                        <span key={i} className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                          {c.document_title} (p.{c.page_number})
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Topic Frequency & Probability Engine */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-300">
              <p className="font-bold text-slate-100 text-sm">Topic Frequency &amp; Trend Analysis</p>
              <p className="mt-1 text-slate-400 leading-relaxed">
                Analyzes indexed curriculum materials for <strong>{unitCode}</strong> to identify
                high-yield questions likely to appear in Section A (Compulsory) and Section B.
              </p>
              <button
                onClick={handleAnalyzeTrends}
                disabled={isLoading}
                className="mt-3 flex items-center gap-2 rounded-xl bg-slate-700 hover:bg-slate-600 px-4 py-2 text-xs font-semibold text-white transition disabled:opacity-50"
              >
                <TrendingUp className="h-4 w-4" />
                {isLoading ? "Analyzing Exam Trends..." : `Analyze Exam Trends for ${unitCode}`}
              </button>
            </div>

            {result && (
              <div className="mt-4 rounded-2xl border border-slate-800 bg-[#090d16] p-6 shadow-inner">
                <AcademicMarkdown content={result} variant="dark" />
              </div>
            )}
          </div>
        )}

        {activeTab === "solve" && (
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
              <label className="text-xs font-bold text-slate-200">
                Paste Exam Question (from past paper or assignment):
              </label>
              <textarea
                value={questionInput}
                onChange={(e) => setQuestionInput(e.target.value)}
                placeholder="e.g. Describe the Banker's Algorithm for deadlock avoidance and calculate the safe state..."
                className="mt-2 h-24 w-full rounded-xl border border-slate-800 bg-[#090d16] p-3 text-xs text-slate-200 placeholder-slate-600 focus:border-emerald-500 focus:outline-none"
              />
              <button
                onClick={handleSolveQuestion}
                disabled={isLoading || !questionInput.trim()}
                className="mt-3 flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition disabled:opacity-50 shadow-md"
              >
                <Send className="h-3.5 w-3.5" />
                {isLoading ? "Formulating Model Answer..." : "Draft Model Answer with Rubric"}
              </button>
            </div>

            {result && (
              <div className="mt-4 rounded-2xl border border-slate-800 bg-[#090d16] p-6 shadow-inner">
                <AcademicMarkdown content={result} variant="dark" />
              </div>
            )}
          </div>
        )}

        {activeTab === "mock" && (
          <div className="space-y-5">
            {!mockPaper ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center text-slate-400">
                <Clock className="mx-auto h-12 w-12 text-emerald-400 mb-3 stroke-[1.5]" />
                <h3 className="text-base font-bold text-slate-200">Timed Mock Exam Simulator</h3>
                <p className="mt-1.5 text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
                  Create a practice paper based on the selected course and available assessment materials.
                </p>
                <button
                  onClick={handleGenerateMockExam}
                  disabled={isLoading}
                  className="mt-4 rounded-xl bg-emerald-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-emerald-500 transition disabled:opacity-50 shadow-md"
                >
                  {isLoading ? "Generating Examination Paper..." : `Generate Mock Exam for ${unitCode}`}
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="rounded-2xl border border-slate-700 bg-[#090d16] p-6 shadow-inner">
                  <div className="flex items-center justify-between border-b border-slate-800 pb-3 mb-4">
                    <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider">
                      Examination Paper: {unitCode}
                    </span>
                    <span className="text-[10px] text-slate-500 font-mono">
                      Exam Ref: {mockExamId?.slice(0, 12)}
                    </span>
                  </div>
                  <div className="max-h-72 overflow-y-auto">
                    <AcademicMarkdown content={mockPaper} variant="dark" />
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4">
                  <label className="text-xs font-semibold text-slate-200">
                    Your Examination Answer Sheet:
                  </label>
                  <textarea
                    value={studentSubmission}
                    onChange={(e) => setStudentSubmission(e.target.value)}
                    placeholder="Type your answers here (Question 1, Question 2, Question 3). Include definitions, formulas, and trade-offs..."
                    className="mt-2 h-36 w-full rounded-xl border border-slate-800 bg-[#090d16] p-3 text-xs text-slate-200 placeholder-slate-600 focus:border-emerald-500 focus:outline-none"
                  />
                  <div className="mt-3 flex justify-end gap-2">
                    <button
                      onClick={handleEvaluateMockExam}
                      disabled={isLoading || !studentSubmission.trim()}
                      className="flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition disabled:opacity-50 shadow-md"
                    >
                      <CheckCircle2 className="h-4 w-4" />
                      <span>
                        {isLoading ? "Grading Against University Rubric..." : "Submit for Lecturer Grading"}
                      </span>
                    </button>
                  </div>
                </div>

                {evaluationResult && (
                  <div className="rounded-2xl border border-emerald-500/40 bg-[#07131a] p-6 shadow-inner">
                    <h4 className="text-xs font-bold text-emerald-400 uppercase tracking-wider mb-3">
                      Official Lecturer Evaluation &amp; Score Breakdown:
                    </h4>
                    <AcademicMarkdown content={evaluationResult} variant="dark" />
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );

  if (isPage) {
    return (
      <div className="min-h-screen w-full bg-[#0b1329] text-slate-100 flex flex-col">
        <header className="sticky top-0 z-40 w-full border-b border-slate-800/80 bg-[#0b1329]/95 backdrop-blur px-4 sm:px-8 py-3.5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800/60 px-3 py-1.5 text-xs font-bold text-slate-300 hover:bg-slate-700 hover:text-white transition"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Back to Campus Home</span>
            </Link>
            <div className="h-4 w-[1px] bg-slate-700 hidden sm:block" />
            <span className="text-xs text-slate-400 font-medium hidden sm:inline">
              Past Exam Questions &amp; Trends ({unitCode})
            </span>
          </div>
        </header>
        <main className="flex-1 p-3 sm:p-6 overflow-y-auto">{innerContent}</main>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-3 sm:p-5 backdrop-blur-md animate-in fade-in">
      {innerContent}
    </div>
  );
};
