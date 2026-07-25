import { BadGatewayException, Injectable } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { JwtService } from '@nestjs/jwt';
import { User } from '../users/entities/user.entity';

export interface DocSignUploadResult {
  id: string;
  originalName: string;
  mimeType: string;
  fileSize: number;
}

/**
 * Talks to doc-sign on behalf of an already-authenticated propflow user.
 * Mints a short-lived service token (shared secret with doc-sign's
 * INTERNAL_SERVICE_SECRET) carrying the propflow org/user identity — doc-sign
 * trusts it rather than re-resolving org membership itself.
 */
@Injectable()
export class DocsignClientService {
  constructor(
    private readonly config: ConfigService,
    private readonly jwtService: JwtService,
  ) {}

  private mintServiceToken(user: User, organizationUuid: string): string {
    return this.jwtService.sign(
      {
        sub: user.uuid,
        org: organizationUuid,
        role: 'Member',
        email: user.email,
        type: 'service',
      },
      {
        secret: this.config.get<string>('INTERNAL_SERVICE_SECRET'),
        expiresIn: '2m',
      },
    );
  }

  async uploadDocument(
    user: User,
    organizationUuid: string,
    file: Express.Multer.File,
    propertyUuid: string,
    unitUuid?: string,
  ): Promise<DocSignUploadResult> {
    const baseUrl = this.config.get<string>('DOCSIGN_BACKEND_URL', 'http://localhost:8000');
    const token = this.mintServiceToken(user, organizationUuid);

    // doc-sign has no properties/units tables of its own — it stores these as
    // opaque UUIDs, so we pass propflow's public uuid, never the internal
    // integer id.
    const form = new FormData();
    form.append(
      'file',
      new Blob([Uint8Array.from(file.buffer)], { type: file.mimetype }),
      file.originalname,
    );
    form.append('property_id', propertyUuid);
    if (unitUuid) form.append('unit_id', unitUuid);

    let response: Response;
    try {
      response = await fetch(`${baseUrl}/documents/upload`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
    } catch {
      throw new BadGatewayException('doc-sign service is unreachable');
    }

    if (!response.ok) {
      const detail = await response.text();
      throw new BadGatewayException(`doc-sign upload failed: ${detail}`);
    }

    const body = (await response.json()) as { data: DocSignUploadResult };
    return body.data;
  }
}
