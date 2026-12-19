import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Evaluation from "./pages/Evaluation";
import Progress from "./pages/Progress";
import Report from "./pages/Report";
import Results from "./pages/Results";
import Review from "./pages/Review";
import Upload from "./pages/Upload";

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Upload />} />
        <Route path="/analyses/:id/progress" element={<Progress />} />
        <Route path="/analyses/:id" element={<Results />} />
        <Route path="/analyses/:id/review" element={<Review />} />
        <Route path="/analyses/:id/report" element={<Report />} />
        <Route path="/evaluation" element={<Evaluation />} />
        <Route path="*" element={<p className="py-10">Page not found.</p>} />
      </Routes>
    </Layout>
  );
}
