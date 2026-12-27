import { convertToModelMessages, createUIMessageStreamResponse, stepCountIs, streamText, toUIMessageStream } from "ai";
import { connect, guardTools, model, SYSTEM } from "../../../lib/agent";

export const maxDuration = 60;

export async function POST(request: Request) {
  const token = request.headers.get("authorization")?.replace("Bearer ", "");
  if (!token) return new Response("Log in first", { status: 401 });
  const { messages } = await request.json();
  const history = await convertToModelMessages(messages);
  const { client, tools } = await connect(token); // fails for a bad token, before Gemini is called

  const result = streamText({
    model: model(), system: SYSTEM, messages: history,
    tools: guardTools(tools, history), stopWhen: stepCountIs(8),
    onFinish: () => client.close(),
    onError: ({ error }) => { console.error("Genie model error:", error); return client.close(); },
  });
  return createUIMessageStreamResponse({ stream: toUIMessageStream({
    stream: result.stream,
    onError: (error) => { console.error("Genie stream error:", error); return error instanceof Error ? error.message : String(error); },
  }) });
}
