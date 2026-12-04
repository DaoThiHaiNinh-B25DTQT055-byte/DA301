import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sắc Việt — Data Analytics AI Agent (Đề 06 - DA301)",
  description:
    "Multi-Skill Data Analytics Agent với 3 chốt kiểm tra HITL, 4 biểu đồ EDA, phân rã Q3 vs Q4 và Agent Chat dựa trên JSON thực.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
