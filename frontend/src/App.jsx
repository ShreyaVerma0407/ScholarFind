import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import Home from "./pages/Home.jsx";
import Results from "./pages/Results.jsx";
import AdvancedSearch from "./pages/AdvancedSearch.jsx";
import IndexExplorer from "./pages/IndexExplorer.jsx";
import Classification from "./pages/Classification.jsx";
import SimilarPapers from "./pages/SimilarPapers.jsx";
import Crawler from "./pages/Crawler.jsx";
import Analytics from "./pages/Analytics.jsx";

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<Home />} />
        <Route path="/search" element={<Results />} />
        <Route path="/advanced" element={<AdvancedSearch />} />
        <Route path="/index" element={<IndexExplorer />} />
        <Route path="/classify" element={<Classification />} />
        <Route path="/similar" element={<SimilarPapers />} />
        <Route path="/crawler" element={<Crawler />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="*" element={<Home />} />
      </Route>
    </Routes>
  );
}