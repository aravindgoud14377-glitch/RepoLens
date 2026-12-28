import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";

import { vscDarkPlus } from "react-syntax-highlighter/dist/esm/styles/prism";
import { 
  useState } from "react";
import "./App.css";
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL;
// =====================================
// 1. INTERFACES
// =====================================

interface Repository {
  valid: boolean;
  message: string;
  repository_name?: string;
  description?: string | null;
  stars?: number;
  language?: string | null;
}
interface SecurityFinding {
    rule_id: string;
    filename: string;
    line: number;
    severity: string;
    message: string;
}
interface AIReviewResponse {
    filename: string;
    review: string;
}

interface SecurityScanResponse {
    repository: string;
    total_findings: number;
    findings: SecurityFinding[];
    scan_errors: any[];
}

interface FileResponse {
  repository: string;
  filename: string;
  content: string;
  line_statistics: {
    total_lines: number;
    code_lines: number;
    blank_lines: number;
    comment_lines: number;
  };
}

interface RepositoryFile {
  name: string;
  path: string;
  type: string;
  line_statistics?: {
    total_lines: number;
    code_lines: number;
    blank_lines: number;
    comment_lines: number;
  };
}

interface CodeStatistics {
  total_lines: number;
  code_lines: number;
  blank_lines: number;
  comment_lines: number;
  todo_count: number;
  fixme_count: number;
  analyzed_files: number;
  print_count: number;
console_log_count: number;
eval_count: number;
pass_count: number;
}

interface AnalysisResponse {
  repository: string;
  total_files: number;
  language_statistics: Record<string, number>;
  code_statistics: CodeStatistics;
  files: RepositoryFile[];
}

interface TreeNode {
  name: string;
  path: string;
  type: "file" | "dir";
  children: TreeNode[];
}

// =====================================
// 2. BUILD FILE TREE
// =====================================

function buildFileTree(files: RepositoryFile[]): TreeNode[] {
  const root: TreeNode[] = [];

  files.forEach((file) => {
    const parts = file.path.split("/");
    let currentLevel = root;

    parts.forEach((part, index) => {
      const isFile = index === parts.length - 1;

      let existingNode = currentLevel.find(
        (node) => node.name === part
      );

      if (!existingNode) {
        existingNode = {
          name: part,
          path: parts.slice(0, index + 1).join("/"),
          type: isFile ? "file" : "dir",
          children: [],
        };

        currentLevel.push(existingNode);
      }

      if (!isFile) {
        currentLevel = existingNode.children;
      }
    });
  });

  return root;
}

// =====================================
// 3. FILE TREE PROPS
// =====================================

interface FileTreeProps {
  nodes: TreeNode[];
  expandedFolders: Set<string>;
  toggleFolder: (path: string) => void;
  selectFile: (path: string) => void;
  selectedFilePath: string;
}

// =====================================
// 4. RECURSIVE FILE TREE COMPONENT
// =====================================

function FileTree({
  nodes,
  expandedFolders,
  toggleFolder,
  selectFile,
  selectedFilePath,
}: FileTreeProps) {
  return (
    <div className="file-tree">

      {nodes.map((node) => {
        const isExpanded = expandedFolders.has(node.path);
        const isSelected = selectedFilePath === node.path;

        return (
          <div key={node.path}>

            <div
              className={`tree-item ${
                isSelected ? "selected" : ""
              }`}
              onClick={() =>
                node.type === "dir"
                  ? toggleFolder(node.path)
                  : selectFile(node.path)
              }
            >

              {node.type === "dir" ? (
                <>
                  {isExpanded ? "📂" : "📁"} {node.name}
                </>
              ) : (
                <>📄 {node.name}</>
              )}

            </div>

            {node.type === "dir" && isExpanded && (
              <div className="tree-children">

                <FileTree
                  nodes={node.children}
                  expandedFolders={expandedFolders}
                  toggleFolder={toggleFolder}
                  selectFile={selectFile}
                  selectedFilePath={selectedFilePath}
                />

              </div>
            )}

          </div>
        );
      })}

    </div>
  );
}
// =====================================
// CODE LANGUAGE DETECTION
// =====================================

function getSyntaxLanguage(filename: string): string {

  const extension = filename.split(".").pop()?.toLowerCase();

  const languageMap: Record<string, string> = {
    py: "python",
    java: "java",
    js: "javascript",
    jsx: "jsx",
    ts: "typescript",
    tsx: "tsx",
    html: "html",
    css: "css",
    json: "json",
    sql: "sql",
    cpp: "cpp",
    c: "c",
    go: "go",
    rs: "rust", 
    md: "markdown",
    rb: "ruby",
    php: "php",
    swift: "swift",
    kt: "kotlin",
    sh: "bash",
    yml: "yaml",
    yaml: "yaml",
    xml: "xml",
  };

  return languageMap[extension || ""] || "text";
}
// =====================================
// 5. MAIN APP COMPONENT
// =====================================

function App() {

  // STATE VARIABLES

  const [repoUrl, setRepoUrl] = useState("");
  const [filePath, setFilePath] = useState("");

  const [result, setResult] = useState<Repository | null>(null);
  const [fileResult, setFileResult] = useState<FileResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState("");

  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState("");

  // FILE EXPLORER STATES

  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(
    new Set()
  );

  const [selectedFilePath, setSelectedFilePath] = useState("");
  const [securityScan, setSecurityScan] =
    useState<SecurityScanResponse | null>(null);
  const [aiReview, setAiReview] = useState<AIReviewResponse | null>(null);

const [aiLoading, setAiLoading] = useState(false);

const [aiError, setAiError] = useState<string | null>(null);
  const [securityLoading, setSecurityLoading] =
      useState(false);

  const [securityError, setSecurityError] =
      useState<string | null>(null);
  // BUILD FILE TREE

  const fileTree = analysis
    ? buildFileTree(analysis.files)
    : [];

  // =====================================
  // 6. TOGGLE FOLDER
  // =====================================

  const toggleFolder = (path: string) => {
    setExpandedFolders((previous) => {
      const updated = new Set(previous);

      if (updated.has(path)) {
        updated.delete(path);
      } else {
        updated.add(path);
      }
      return updated;
    });
  };
  const severityCounts = {
    critical: securityScan?.findings.filter(
      (finding) => finding.severity.toUpperCase() === "CRITICAL"
    ).length ?? 0,
    high: securityScan?.findings.filter(
      (finding) => finding.severity.toUpperCase() === "ERROR"
    ).length ?? 0,
    medium: securityScan?.findings.filter(
      (finding) => finding.severity.toUpperCase() === "WARNING"
    ).length ?? 0,
    low: securityScan?.findings.filter(
      (finding) => finding.severity.toUpperCase() === "INFO"
    ).length ?? 0,
  };

  // =====================================
  // 7. SELECT FILE
  // =====================================

  const selectFile = (path: string) => {
  setSelectedFilePath(path);
  setFilePath(path);
  setFileResult(null);
  setFileError("");

  void readRepositoryFile(path);
};

  // =====================================
  // 8. VALIDATE REPOSITORY
  // =====================================

  const validateRepository = async () => {
    setLoading(true);
    setResult(null);

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/repositories/validate`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            repo_url: repoUrl,
          }),
        }
      );

      const data: Repository = await response.json();

      if (!response.ok) {
        throw new Error(data.message || "Repository validation failed");
      }

      setResult(data);

    } catch (error) {
      setResult({
        valid: false,
        message:
          error instanceof Error
            ? error.message
            : "Unable to connect to backend.",
      });

    } finally {
      setLoading(false);
    }
  };

  // =====================================
  // 9. READ REPOSITORY FILE
  // =====================================

  const readRepositoryFile = async (path?: string) => {
    setFileLoading(true);
    setFileResult(null);
    setFileError("");
    const pathToRead = path ?? filePath;
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/repositories/read-file`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            repo_url: repoUrl,
            file_path: pathToRead,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Unable to read file");
      }

      setFileResult(data as FileResponse);

    } catch (error) {
      setFileError(
        error instanceof Error
          ? error.message
          : "Unable to connect to backend."
      );

    } finally {
      setFileLoading(false);
    }
  };

  // =====================================
  // 10. ANALYZE REPOSITORY
  // =====================================

  const analyzeRepository = async () => {
    setAnalysisLoading(true);
    setAnalysis(null);
    setAnalysisError("");

    setExpandedFolders(new Set());
    setSelectedFilePath("");
    setFileResult(null);

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/repositories/analyze`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            repo_url: repoUrl,
          }),
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Repository analysis failed"
        );
      }

      setAnalysis(data as AnalysisResponse);

    } catch (error) {
      setAnalysisError(
        error instanceof Error
          ? error.message
          : "Unable to connect to backend."
      );

    } finally {
      setAnalysisLoading(false);
    }
  };
const runSecurityScan = async () => {
    setSecurityLoading(true);
    setSecurityError(null);
    setSecurityScan(null);

    try {
        const response = await fetch(
            `${API_BASE_URL}/api/repositories/security-scan`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    repo_url: repoUrl,
                }),
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Security scan failed"
            );
        }

        setSecurityScan(data);

    } catch (error) {
        setSecurityError(
            error instanceof Error
                ? error.message
                : "Something went wrong"
        );

    } finally {
        setSecurityLoading(false);
    }
};
const runAIReview = async () => {
    if (!fileResult?.content) {
        setAiError("Please select a file before running AI review.");
        return;
    }

    setAiLoading(true);
    setAiError(null);
    setAiReview(null);

    try {
        const response = await fetch(
            `${API_BASE_URL}/api/ai/code-review`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({
                    filename: fileResult.filename,
                    code: fileResult.content,
                }),
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "AI code review failed");
        }

        setAiReview(data);

    } catch (error) {
        setAiError(
            error instanceof Error
                ? error.message
                : "Something went wrong"
        );
    } finally {
        setAiLoading(false);
    }
};
  // =====================================
  // 11. UI
  // =====================================

  return (
    <div className="container">

      <h1>RepoLens</h1>

      <p>AI-Powered Code Intelligence Platform</p>

      {/* REPOSITORY VALIDATION */}

      <div className="search-box">

        <input
          type="text"
          placeholder="Enter GitHub Repository URL"
          value={repoUrl}
          onChange={(e) => setRepoUrl(e.target.value)}
        />

        <button
          onClick={validateRepository}
          disabled={loading || !repoUrl.trim()}
        >
          {loading ? "Validating..." : "Validate Repository"}
        </button>

      </div>

      {/* REPOSITORY INFORMATION */}

      {result && (
        <div className="result-card">

          <h2>
            {result.valid
              ? "Repository Found ✅"
              : "Validation Failed ❌"}
          </h2>

          <p>{result.message}</p>

          {result.valid && (
            <div className="repository-details">

              <h3>Repository Information</h3>

              <p>
                <strong>Repository:</strong>{" "}
                {result.repository_name}
              </p>

              <p>
                <strong>Description:</strong>{" "}
                {result.description || "No description available"}
              </p>

              <p>
                <strong>Stars:</strong> ⭐ {result.stars}
              </p>

              <p>
                <strong>Language:</strong>{" "}
                {result.language || "Not specified"}
              </p>

            </div>
          )}

        </div>
      )}

      {/* READ FILE */}

      <div className="file-section">

        <h2>Read Repository File 📂</h2>

        <input
          type="text"
          placeholder="Enter file path"
          value={filePath}
          onChange={(e) => setFilePath(e.target.value)}
        />

        <button
          onClick={() => readRepositoryFile()}
          disabled={
            fileLoading ||
            !repoUrl.trim() ||
            !filePath.trim()
          }
        >
          {fileLoading ? "Reading File..." : "Read File"}
        </button>

      </div>

      {/* ANALYZE REPOSITORY */}

      <div className="analysis-section">

        <h2>Analyze Entire Repository 🔍</h2>

        <button
          onClick={analyzeRepository}
          disabled={analysisLoading || !repoUrl.trim()}
        >
          {analysisLoading
            ? "Analyzing Repository..."
            : "Analyze Repository"}
        </button>
<button
    className="security-scan-button"
    onClick={runSecurityScan}
    disabled={securityLoading || !repoUrl.trim()}
>
    {securityLoading
        ? "Scanning Repository..."
        : "Run Security Scan"}
</button>
{securityError && (
    <div className="security-error">
        {securityError}
    </div>
)}

{securityScan && (
    <section className="security-results">

        <h2>Security Scan Results</h2>

        <p className="scanned-repository">
            Repository: {securityScan.repository}
        </p>

        <div className="security-summary">
            <div className="security-summary-card">
                <h3>Total Findings</h3>
                <p>{securityScan.total_findings}</p>
            </div>

            <div className="security-summary-card">
                <h3>Scan Errors</h3>
                <p>{securityScan.scan_errors.length}</p>
            </div>
          <div className="security-findings">

    <h3>Security Findings</h3>

    {securityScan.findings.length === 0 ? (
        <div className="no-findings">
            <span>✓</span>
            <h4>No Security Issues Detected</h4>
            <p>
                Semgrep did not detect any matching issues
                in the scanned repository.
            </p>
        </div>
        
    ) : (
        securityScan.findings.map((finding, index) => (
            <div className="finding-card" key={index}>

               <div className="finding-header">
    <span className={`severity-badge ${finding.severity.toLowerCase()}`}>
        {finding.severity}
    </span>

    <span>Line {finding.line}</span>
</div>

                <h4>{finding.rule_id}</h4>

                <p>{finding.message}</p>

                <small>{finding.filename}</small>

            </div>
        ))
    )}

</div>
<div className="severity-grid">

    <div className="severity-card critical">
        <h3>Critical</h3>
        <p>{severityCounts.critical}</p>
    </div>

    <div className="severity-card high">
        <h3>High</h3>
        <p>{severityCounts.high}</p>
    </div>

    <div className="severity-card medium">
        <h3>Medium</h3>
        <p>{severityCounts.medium}</p>
    </div>

    <div className="severity-card low">
        <h3>Low</h3>
        <p>{severityCounts.low}</p>
    </div>

</div>
            <div className="security-summary-card">
                <h3>Scan Status</h3>
                <p>
                    {securityScan.scan_errors.length === 0
                        ? "Completed"
                        : "Completed with errors"}
                </p>
            </div>
        </div>

    </section>
)}
      </div>

      {/* ANALYSIS ERROR */}

      {analysisError && (
        <div className="result-card">

          <h3>Analysis Failed ❌</h3>

          <p>{analysisError}</p>

        </div>
      )}

      {/* ANALYSIS RESULTS */}

      {analysis && (
        <div className="result-card">

          <h2>Repository Analysis Completed ✅</h2>

          <p>
            <strong>Repository:</strong>{" "}
            {analysis.repository}
          </p>

          <h3>Total Files: {analysis.total_files}</h3>

          {/* CODE STATISTICS */}

          <h3>Code Statistics</h3>

          <div className="code-stats">

            <div className="code-card">
  <h4>TODO Items</h4>
  <p>{analysis.code_statistics.todo_count}</p>
</div>

<div className="code-card">
  <h4>FIXME Items</h4>
  <p>{analysis.code_statistics.fixme_count}</p>
</div>

            <div className="code-card">
              <h4>Code Lines</h4>
              <p>{analysis.code_statistics.code_lines}</p>
            </div>
<div className="code-card">
              <h4>Total Lines</h4>
              <p>{analysis.code_statistics.total_lines}</p>
            </div>
            <div className="code-card">
              <h4>Blank Lines</h4>
              <p>{analysis.code_statistics.blank_lines}</p>
            </div>

            <div className="code-card">
              <h4>Comment Lines</h4>
              <p>{analysis.code_statistics.comment_lines}</p>
            </div>
            <div className="code-card">
  <h4>Print Statements</h4>
  <p>{analysis.code_statistics.print_count}</p>
</div>

<div className="code-card">
  <h4>Console Logs</h4>
  <p>{analysis.code_statistics.console_log_count}</p>
</div>

<div className="code-card">
  <h4>Eval Usage</h4>
  <p>{analysis.code_statistics.eval_count}</p>
</div>

<div className="code-card">
  <h4>Pass Statements</h4>
  <p>{analysis.code_statistics.pass_count}</p>
</div>

          </div>

          <p>
            Analyzed Files:{" "}
            {analysis.code_statistics.analyzed_files}
          </p>

          {/* LANGUAGE STATISTICS */}

          <h3>Language Statistics</h3>

          <div className="language-stats">

            {Object.entries(analysis.language_statistics).map(
              ([language, count]) => (
                <div className="language-card" key={language}>
                  <h4>{language}</h4>
                  <p>{count} files</p>
                </div>
              )
            )}

          </div>

          {/* INTERACTIVE FILE EXPLORER */}

          <h3>Repository File Explorer 📂</h3>

          <div className="explorer-container">

            <div className="explorer-header">
              <h4>📁 {analysis.repository}</h4>
            </div>

            <FileTree
              nodes={fileTree}
              expandedFolders={expandedFolders}
              toggleFolder={toggleFolder}
              selectFile={selectFile}
              selectedFilePath={selectedFilePath}
            />

          </div>

          {selectedFilePath && (
            <p className="selected-file">
              Selected File: <strong>{selectedFilePath}</strong>
            </p>
          )}

        </div>
      )}

      {/* FILE ERROR */}

      {fileError && (
        <div className="result-card">

          <h3>Unable to Read File ❌</h3>

          <p>{fileError}</p>

        </div>
      )}

    {/* PROFESSIONAL CODE VIEWER */}

{fileResult && (
  <div className="result-card code-viewer">

    <div className="code-viewer-header">

      <div>
        <h2>Code Viewer 💻</h2>
  {/* INDIVIDUAL FILE STATISTICS */}

<div className="code-stats">

  <div className="code-card">
    <h4>Total Lines</h4>
    <p>{fileResult.line_statistics.total_lines}</p>
  </div>

  <div className="code-card">
    <h4>Code Lines</h4>
    <p>{fileResult.line_statistics.code_lines}</p>
  </div>

  <div className="code-card">
    <h4>Blank Lines</h4>
    <p>{fileResult.line_statistics.blank_lines}</p>
  </div>

  <div className="code-card">
    <h4>Comment Lines</h4>
    <p>{fileResult.line_statistics.comment_lines}</p>
  </div>

</div>
        <p>
          <strong>Repository:</strong>{" "}
          {fileResult.repository}
        </p>

        <p>
          <strong>File:</strong>{" "}
          {fileResult.filename}
        </p>

  {/* AI CODE REVIEW BUTTON */}
        <button
        
  className="ai-review-button"
  onClick={runAIReview}
  disabled={aiLoading || !fileResult}
>
  {aiLoading ? "AI Reviewing..." : "🤖 Review Code with AI"}
</button>
      </div>

      <span className="language-badge">
        {getSyntaxLanguage(fileResult.filename).toUpperCase()}
      </span>

    </div>

    <div className="code-viewer-content">

 <SyntaxHighlighter
  language={getSyntaxLanguage(fileResult.filename)}
  style={vscDarkPlus}
  showLineNumbers
  wrapLongLines={false}
  customStyle={{
    margin: 0,
    padding: "20px",
    background: "#080e1a",
    fontSize: "13px",
    lineHeight: "1.7",
    textAlign: "left",
    whiteSpace: "pre",
    overflowX: "auto",
  }}
  lineNumberStyle={{
    color: "#64748b",
    minWidth: "3em",
    paddingRight: "16px",
  }}
>
  {fileResult.content.replace(/\r\n/g, "\n").replace(/\r/g, "\n")}
</SyntaxHighlighter>

    </div>

  </div>
)}
{/* AI REVIEW RESULTS */}
{aiError && (
  <div className="ai-error">
    <h3>AI Review Error</h3>
    <p>{aiError}</p>
  </div>
)}

{aiReview && (
  <div className="ai-review-results">

    <h2>🤖 AI Code Review</h2>

    <p>
      <strong>Reviewed File:</strong> {aiReview.filename}
    </p>

    <div className="ai-review-content">
      <pre>{aiReview.review}</pre>
    </div>

  </div>
)}

    </div>
  );
}

export default App;