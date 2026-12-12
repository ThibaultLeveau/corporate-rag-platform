import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import { Status, browserLocale } from "./status";

const lang = browserLocale(navigator.language);
document.documentElement.lang = lang;
const root = document.getElementById("root");
if (root)
  createRoot(root).render(<Status lang={lang} page={location.pathname} />);
