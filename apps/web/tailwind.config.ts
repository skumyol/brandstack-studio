import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F6F1EA",
        stonepanel: "#EEE8DF",
        ink: "#242321",
        muted: "#77716A",
        line: "#DDD5CA",
        accent: "#5D4A3E"
      },
      boxShadow: { studio: "0 16px 40px rgba(36,35,33,0.08)" }
    }
  },
  plugins: []
};
export default config;
