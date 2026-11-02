import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F7F7F2",
        stonepanel: "#EEEFE8",
        ink: "#202D28",
        muted: "#666D65",
        line: "#DCDFD5",
        accent: "#365B47"
      },
      boxShadow: { studio: "0 2px 8px rgba(32,45,40,0.025)" }
    }
  },
  plugins: []
};
export default config;
