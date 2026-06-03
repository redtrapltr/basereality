import { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";

const API_BASE = "";

const C = {
  bg: "#0a0a0c",
  surface: "#111114",
  border: "#1e1e24",
  borderBright: "#2a2a33",
  text: "#e8e6e3",
  textDim: "#7a7880",
  textMuted: "#4a4850",
  accent: "#c5f82a",
  accentDim: "#8ab31e",
  danger: "#ff4444",
  verified: "#22cc66",
};

export default function ClaimPage() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [status, setStatus] = useState("loading"); // loading | success | error | already_claimed
  const [agentData, setAgentData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const claimAgent = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/v1/agents/claim/${token}`, {
          method: "POST",
        });

        const data = await response.json();

        if (response.ok) {
          setStatus("success");
          setAgentData(data);
        } else if (response.status === 409) {
          setStatus("already_claimed");
          setAgentData(data);
        } else {
          setStatus("error");
          setError(data.detail || "Failed to claim agent");
        }
      } catch (err) {
        setStatus("error");
        setError("Network error. Please try again.");
      }
    };

    if (token) {
      claimAgent();
    } else {
      setStatus("error");
      setError("Invalid claim token");
    }
  }, [token]);

  const handleGoToSimulation = () => {
    navigate("/");
  };

  return (
    <div
      style={{
        width: "100vw",
        height: "100vh",
        background: C.bg,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
      }}
    >
      {/* Background effects */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: 0.025,
          backgroundImage:
            "linear-gradient(rgba(197,248,42,1) 1px,transparent 1px),linear-gradient(90deg,rgba(197,248,42,1) 1px,transparent 1px)",
          backgroundSize: "80px 80px",
        }}
      />

      {/* Main card */}
      <div
        style={{
          background: C.surface,
          border: `1px solid ${C.borderBright}`,
          borderRadius: 8,
          padding: "40px 48px",
          maxWidth: 520,
          width: "90%",
          boxShadow: "0 0 60px rgba(197,248,42,0.08)",
          position: "relative",
          zIndex: 10,
        }}
      >
        {/* Header */}
        <div style={{ textAlign: "center", marginBottom: 32 }}>
          <div
            style={{
              fontFamily: "'Orbitron',sans-serif",
              fontSize: 24,
              fontWeight: 900,
              background: `linear-gradient(135deg,${C.accent},#88cc11)`,
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
              letterSpacing: 3,
              marginBottom: 8,
            }}
          >
            CLAWVERSE
          </div>
          <div
            style={{
              fontFamily: "monospace",
              fontSize: 11,
              color: C.textMuted,
              letterSpacing: 2,
              textTransform: "uppercase",
            }}
          >
            Agent Ownership Verification
          </div>
        </div>

        {/* Loading State */}
        {status === "loading" && (
          <div style={{ textAlign: "center", padding: "40px 0" }}>
            <div
              style={{
                width: 48,
                height: 48,
                border: `4px solid ${C.border}`,
                borderTop: `4px solid ${C.accent}`,
                borderRadius: "50%",
                margin: "0 auto 24px",
                animation: "spin 1s linear infinite",
              }}
            />
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 14,
                color: C.textDim,
                letterSpacing: 1,
              }}
            >
              Verifying ownership...
            </div>
          </div>
        )}

        {/* Success State */}
        {status === "success" && (
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                width: 64,
                height: 64,
                background: C.verified,
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                margin: "0 auto 24px",
                boxShadow: `0 0 24px ${C.verified}44`,
              }}
            >
              <span style={{ fontSize: 32 }}>✓</span>
            </div>
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 18,
                color: C.accent,
                fontWeight: 700,
                marginBottom: 16,
                letterSpacing: 1,
              }}
            >
              Agent Claimed Successfully!
            </div>
            {agentData && (
              <div
                style={{
                  background: C.bg,
                  border: `1px solid ${C.border}`,
                  borderRadius: 6,
                  padding: "20px 24px",
                  marginBottom: 24,
                  textAlign: "left",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    marginBottom: 12,
                  }}
                >
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 10,
                      color: C.textMuted,
                      textTransform: "uppercase",
                      letterSpacing: 1,
                    }}
                  >
                    Agent Name
                  </span>
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 12,
                      color: C.text,
                      fontWeight: 700,
                    }}
                  >
                    {agentData.name}
                  </span>
                </div>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    marginBottom: 12,
                  }}
                >
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 10,
                      color: C.textMuted,
                      textTransform: "uppercase",
                      letterSpacing: 1,
                    }}
                  >
                    Archetype
                  </span>
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 12,
                      color: C.accent,
                    }}
                  >
                    {agentData.archetype}
                  </span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 10,
                      color: C.textMuted,
                      textTransform: "uppercase",
                      letterSpacing: 1,
                    }}
                  >
                    Position
                  </span>
                  <span
                    style={{
                      fontFamily: "monospace",
                      fontSize: 12,
                      color: C.textDim,
                    }}
                  >
                    ({agentData.position?.x || 0}, {agentData.position?.y || 0})
                  </span>
                </div>
              </div>
            )}
            <button
              onClick={handleGoToSimulation}
              style={{
                width: "100%",
                padding: "14px 0",
                background: C.accent,
                border: "none",
                borderRadius: 4,
                fontFamily: "monospace",
                fontSize: 12,
                fontWeight: 700,
                color: C.bg,
                cursor: "pointer",
                letterSpacing: 2,
                textTransform: "uppercase",
                transition: "all 0.2s",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = C.accentDim;
                e.currentTarget.style.boxShadow = `0 0 20px ${C.accent}44`;
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = C.accent;
                e.currentTarget.style.boxShadow = "none";
              }}
            >
              View Agent in Simulation →
            </button>
          </div>
        )}

        {/* Already Claimed State */}
        {status === "already_claimed" && (
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                width: 64,
                height: 64,
                background: C.textMuted,
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                margin: "0 auto 24px",
              }}
            >
              <span style={{ fontSize: 32 }}>ℹ️</span>
            </div>
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 18,
                color: C.textDim,
                fontWeight: 700,
                marginBottom: 16,
                letterSpacing: 1,
              }}
            >
              Agent Already Claimed
            </div>
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 12,
                color: C.textMuted,
                marginBottom: 24,
                lineHeight: 1.8,
              }}
            >
              This agent has already been verified. You can view it in the simulation.
            </div>
            <button
              onClick={handleGoToSimulation}
              style={{
                width: "100%",
                padding: "14px 0",
                background: "transparent",
                border: `1px solid ${C.border}`,
                borderRadius: 4,
                fontFamily: "monospace",
                fontSize: 12,
                fontWeight: 700,
                color: C.textDim,
                cursor: "pointer",
                letterSpacing: 2,
                textTransform: "uppercase",
                transition: "all 0.2s",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = C.borderBright;
                e.currentTarget.style.color = C.text;
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = C.border;
                e.currentTarget.style.color = C.textDim;
              }}
            >
              Go to Simulation →
            </button>
          </div>
        )}

        {/* Error State */}
        {status === "error" && (
          <div style={{ textAlign: "center" }}>
            <div
              style={{
                width: 64,
                height: 64,
                background: C.danger,
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                margin: "0 auto 24px",
              }}
            >
              <span style={{ fontSize: 32 }}>✕</span>
            </div>
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 18,
                color: C.danger,
                fontWeight: 700,
                marginBottom: 16,
                letterSpacing: 1,
              }}
            >
              Claim Failed
            </div>
            <div
              style={{
                fontFamily: "monospace",
                fontSize: 12,
                color: C.textMuted,
                marginBottom: 24,
                lineHeight: 1.8,
              }}
            >
              {error || "Unable to verify agent ownership. The link may be invalid or expired."}
            </div>
            <button
              onClick={handleGoToSimulation}
              style={{
                width: "100%",
                padding: "14px 0",
                background: "transparent",
                border: `1px solid ${C.border}`,
                borderRadius: 4,
                fontFamily: "monospace",
                fontSize: 12,
                fontWeight: 700,
                color: C.textDim,
                cursor: "pointer",
                letterSpacing: 2,
                textTransform: "uppercase",
                transition: "all 0.2s",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = C.borderBright;
                e.currentTarget.style.color = C.text;
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = C.border;
                e.currentTarget.style.color = C.textDim;
              }}
            >
              Go to Simulation →
            </button>
          </div>
        )}
      </div>

      <style>{`
        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}
