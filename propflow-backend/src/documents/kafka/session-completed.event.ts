/** Published by doc-sign to topic `docsign.session.completed` when every recipient has signed. */
export interface SessionCompletedEvent {
  documentId: string; // doc-sign's document uuid — matches PropertyDocument.docSignId
  sessionId: string;
  completedAt: string;
}
