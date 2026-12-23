import "@fontsource/chakra-petch/latin-500.css";
import "@fontsource/chakra-petch/latin-600.css";
import "@fontsource-variable/dm-sans/wght.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { ID_DATOS, InformeSuelto } from "./componentes/InformeSuelto";
import "./estilos.css";

const informe = document.getElementById(ID_DATOS);   // solo está en la página que se baja para compartir
createRoot(document.getElementById("raiz")!).render(<StrictMode>{informe ? <InformeSuelto {...JSON.parse(informe.textContent)} /> : <App />}</StrictMode>);
