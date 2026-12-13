import type { Metadata } from "next";
import "@xyflow/react/dist/style.css";
import "./globals.css";
import { AuthProvider } from "@/components/AuthProvider";

export const metadata: Metadata = {
  title: "Knowledge Graph Builder",
  description: "Live lecture & meeting knowledge graphs: concepts, decisions, actions and contradictions in real time.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="h-full">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
