import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Paper Trader — AI Self-Learning Engine",
  description: "AI-powered self-learning Indian stock trading engine",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet" />
      </head>
      <body style={{ display: "flex", flexDirection: "column", height: "100vh", overflow: "hidden" }}>{children}</body>
    </html>
  );
}
