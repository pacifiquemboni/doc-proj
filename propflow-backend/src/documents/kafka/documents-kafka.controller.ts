import { Controller, Logger } from '@nestjs/common';
import { EventPattern, Payload } from '@nestjs/microservices';
import { DocumentsService } from '../documents.service';
import type { SessionCompletedEvent } from './session-completed.event';

@Controller()
export class DocumentsKafkaController {
  private readonly logger = new Logger(DocumentsKafkaController.name);

  constructor(private readonly documentsService: DocumentsService) {}

  @EventPattern('docsign.session.completed')
  async onSessionCompleted(@Payload() message: SessionCompletedEvent): Promise<void> {
    this.logger.log(`Received docsign.session.completed: ${JSON.stringify(message)}`);
    try {
      await this.documentsService.handleSessionCompleted(message);
    } catch (err) {
      this.logger.error(
        `Failed to process docsign.session.completed for document ${message.documentId}`,
        err instanceof Error ? err.stack : String(err),
      );
      // Swallow — this is a fire-and-forget notification, not a request/response
      // call. Throwing here would only cause kafkajs to retry redelivery of a
      // message that will keep failing for the same reason.
    }
  }
}
