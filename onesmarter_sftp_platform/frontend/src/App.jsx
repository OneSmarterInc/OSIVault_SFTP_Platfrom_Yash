import React, { useCallback, useEffect, useState } from "react";
import {
  detectVisitorOS,
  fetchPlatformOverview,
  fetchPlatformStatusSummary,
  fetchReleasesCatalog,
} from "./api/client";
import AskAiWidget from "./components/AskAiWidget";
import DownloadsSection from "./components/DownloadsSection";
import EnterpriseWorkbenchSection from "./components/EnterpriseWorkbenchSection";
import Footer from "./components/Footer";
import HeroSection from "./components/HeroSection";
import IntegrationsSecuritySection from "./components/IntegrationsSecuritySection";
import Navbar from "./components/Navbar";
import PlatformTabsSection from "./components/PlatformTabsSection";
import PricingSection from "./components/PricingSection";
import SecurityFaqSection from "./components/SecurityFaqSection";
import TrialModal from "./components/TrialModal";

export default function App() {
  const [overview, setOverview] = useState(null);
  const [releaseCatalog, setReleaseCatalog] = useState(null);
  const [statusSummary, setStatusSummary] = useState(null);
  const [detectedOs] = useState(() => detectVisitorOS());
  const [trialModalMode, setTrialModalMode] = useState(null);
  const [error, setError] = useState("");

  const loadReleases = useCallback(async () => {
    try {
      const [rel, st] = await Promise.all([fetchReleasesCatalog(), fetchPlatformStatusSummary()]);
      setReleaseCatalog(rel);
      setStatusSummary(st);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    async function bootstrap() {
      try {
        const [ov, rel, st] = await Promise.all([
          fetchPlatformOverview(),
          fetchReleasesCatalog(),
          fetchPlatformStatusSummary(),
        ]);
        setOverview(ov);
        setReleaseCatalog(rel);
        setStatusSummary(st);
      } catch (err) {
        setError(err.message);
      }
    }
    bootstrap();
  }, []);

  const recommendedRelease =
    (releaseCatalog?.releases || []).find((r) => r.platform === detectedOs) ||
    (releaseCatalog?.releases || [])[0];

  return (
    <div>
      <Navbar
        onOpenTrial={(m) => setTrialModalMode(m)}
        statusSummary={statusSummary}
        clientVersion={releaseCatalog?.version}
      />

      {error && (
        <div style={{ background: "#fef2f2", color: "#991b1b", padding: "10px 24px", fontSize: 13, textAlign: "center", borderBottom: "1px solid #fecaca" }}>
          Unable to reach Django API ({error}). Start Django DRF backend on port 8002 (`python manage.py runserver 8002`).
        </div>
      )}

      <HeroSection
        awards={overview?.awards}
        onOpenTrial={(m) => setTrialModalMode(m)}
        recommendedRelease={recommendedRelease}
      />

      <PlatformTabsSection pillars={overview?.pillars} />

      <DownloadsSection
        releaseCatalog={releaseCatalog}
        detectedOs={detectedOs}
        onReloadReleases={loadReleases}
      />

      <EnterpriseWorkbenchSection
        comparisonMatrix={overview?.comparison_matrix}
        useCases={overview?.use_cases}
      />

      <IntegrationsSecuritySection integrations={overview?.integrations} />

      <PricingSection plans={overview?.pricing} onOpenTrial={(m) => setTrialModalMode(m)} />

      <SecurityFaqSection faqs={overview?.faqs} onOpenTrial={(m) => setTrialModalMode(m)} />

      <Footer onOpenTrial={(m) => setTrialModalMode(m)} />

      <AskAiWidget />

      {trialModalMode && (
        <TrialModal mode={trialModalMode} onClose={() => setTrialModalMode(null)} />
      )}
    </div>
  );
}
