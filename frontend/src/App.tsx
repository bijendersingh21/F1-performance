import React, { useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { ConstructorsPage } from "./pages/ConstructorsPage";
import { DriversPage } from "./pages/DriversPage";
import { EraComparePage } from "./pages/EraComparePage";
import { HeadToHeadPage } from "./pages/HeadToHeadPage";
import { HomePage } from "./pages/HomePage";
import { PitTyresOvertakesPage } from "./pages/PitTyresOvertakesPage";
import { RaceAnalysisPage } from "./pages/RaceAnalysisPage";
import { RacesPage } from "./pages/RacesPage";
import { StandingsPage } from "./pages/StandingsPage";
import { TeammatesPage } from "./pages/TeammatesPage";

export const App: React.FC = () => {
  const [season, setSeason] = useState<number>(2026);

  return (
    <BrowserRouter>
      <Layout season={season} onSeasonChange={setSeason}>
        <Routes>
          <Route path="/" element={<HomePage season={season} />} />
          <Route path="/races" element={<RacesPage season={season} />} />
          <Route
            path="/race-analysis"
            element={<RaceAnalysisPage season={season} onSeasonChange={setSeason} />}
          />
          <Route
            path="/race-analysis/:raceId"
            element={<RaceAnalysisPage season={season} onSeasonChange={setSeason} />}
          />
          <Route path="/standings" element={<StandingsPage season={season} />} />
          <Route path="/drivers" element={<DriversPage season={season} />} />
          <Route path="/drivers/:driverId" element={<DriversPage season={season} />} />
          <Route path="/teammates" element={<TeammatesPage season={season} />} />
          <Route path="/constructors" element={<ConstructorsPage season={season} />} />
          <Route path="/h2h" element={<HeadToHeadPage season={season} />} />
          <Route path="/pit-tyres" element={<PitTyresOvertakesPage season={season} />} />
          <Route path="/era-compare" element={<EraComparePage />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
};

export default App;
