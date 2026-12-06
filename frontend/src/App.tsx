import { useState } from "react";
import "./App.css";

interface Repository {
  valid: boolean;
  message: string;
  repository_name?: string;
  description?: string | null;
  stars?: number;
  language?: string | null;
}

function App() {
  const [repoUrl, setRepoUrl] = useState("");
  const [result, setResult] = useState<Repository | null>(null);
  const [loading, setLoading] = useState(false);

  const validateRepository = async () => {
    setLoading(true);
    setResult(null);

    try {
      const response = await fetch(
        "http://127.0.0.1:8000/api/repositories/validate",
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

      setResult(data);

    } catch (error) {
      setResult({
        valid: false,
        message: "Unable to connect to backend.",
      });
    }

    setLoading(false);
  };

  return (
    <div className="container">

      <h1>RepoLens</h1>

      <p>AI-Powered Code Intelligence Platform</p>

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
          {loading ? "Analyzing..." : "Validate Repository"}
        </button>

      </div>

      {result && (
        <div className="result-card">

          <h2>
            {result.valid ? "Repository Found ✅" : "Validation Failed ❌"}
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

    </div>
  );
}

export default App;