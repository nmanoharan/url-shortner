import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MCP Link Control Room",
  description:
    "An agentic URL shortener with natural-language commands, MCP-style tools, semantic cache, and analytics.",
  icons: {
    icon: "/favicon.svg",
    shortcut: "/favicon.svg",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
