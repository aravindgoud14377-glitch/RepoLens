import { useEffect, useState } from "react";
import "./App.css";

function App() {
  const [backendStatus, setBackendStatus] = useState("Checking...");

  useEffect(() => {
    fetch("http://127.0.0.1:8000/health")
      .then((res) => res.json())
      .then((data) => setBackendStatus(data.status))
      .catch(() => setBackendStatus("Disconnected"));
  }, []);

  return (
    <div className="container">
      <header>
        <h1>RepoLens</h1>
        <p>AI-Powered Code Intelligence Platform</p>
      </header>

      <section className="welcome">
        <h2>Welcome to RepoLens 🚀</h2>
        <p>
          Understand your code. Detect potential issues.
          Improve your software.
        </p>
        <button>Connect Repository</button>
      </section>

      <section className="dashboard">
        <div className="card">
          <h3>Repositories</h3>
          <h2>0</h2>
        </div>

        <div className="card">
          <h3>Issues Detected</h3>
          <h2>0</h2>
        </div>

        <div className="card">
          <h3>Code Reviews</h3>
          <h2>0</h2>
        </div>
      </section>

      <p className="status">
        Backend Status: {backendStatus}
      </p>
    </div>
  );
}

export default App;