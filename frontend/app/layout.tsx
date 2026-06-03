import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "OTP Automation Platform",
  description: "Intelligent web automation — auto register, login, and OTP trigger on any website.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-grid min-h-screen">
        {/* Ambient glow blobs */}
        <div style={{
          position: 'fixed', inset: 0, pointerEvents: 'none', zIndex: 0, overflow: 'hidden',
        }}>
          <div style={{
            position: 'absolute', top: '-20%', left: '-10%',
            width: '600px', height: '600px',
            background: 'radial-gradient(circle, rgba(99,102,241,0.12) 0%, transparent 70%)',
            borderRadius: '50%',
          }} />
          <div style={{
            position: 'absolute', bottom: '-15%', right: '-10%',
            width: '500px', height: '500px',
            background: 'radial-gradient(circle, rgba(168,85,247,0.1) 0%, transparent 70%)',
            borderRadius: '50%',
          }} />
        </div>
        <div style={{ position: 'relative', zIndex: 1 }}>
          {children}
        </div>
      </body>
    </html>
  );
}
