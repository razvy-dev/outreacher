import type { Metadata } from "next";
import { ChatWorkspace } from "@/components/chat/chat-workspace";

export const metadata: Metadata = {
  title: "Organization Knowledge Chat · Outreacher",
  description:
    "Ask grounded questions over your organization profile, brand guidelines, ICPs, and products via MCP RAG.",
};

export default function OrganizationChatPage() {
  return <ChatWorkspace />;
}
