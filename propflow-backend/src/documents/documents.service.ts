import { BadRequestException, Injectable, NotFoundException } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { Repository } from 'typeorm';
import { PropertyDocument } from './entities/document.entity';
import { Organization } from '../organization/entities/organization.entity';
import { Property } from '../properties/entities/property.entity';
import { Unit } from '../units/entities/unit.entity';
import { Lease } from '../leases/entities/lease.entity';
import { User } from '../users/entities/user.entity';
import { UploadDocumentDto } from './dto/upload-document.dto';
import { DocsignClientService } from './docsign-client.service';
import { DocumentStatus } from '../common/enums';

@Injectable()
export class DocumentsService {
  constructor(
    @InjectRepository(PropertyDocument)
    private readonly documentRepo: Repository<PropertyDocument>,
    @InjectRepository(Organization)
    private readonly organizationRepo: Repository<Organization>,
    @InjectRepository(Property)
    private readonly propertyRepo: Repository<Property>,
    @InjectRepository(Unit)
    private readonly unitRepo: Repository<Unit>,
    @InjectRepository(Lease)
    private readonly leaseRepo: Repository<Lease>,
    private readonly docsignClient: DocsignClientService,
  ) {}

  async upload(
    orgId: number,
    dto: UploadDocumentDto,
    file: Express.Multer.File,
    user: User,
  ): Promise<PropertyDocument> {
    const organization = await this.organizationRepo.findOne({ where: { id: orgId } });
    if (!organization) throw new NotFoundException('Organization not found');

    const property = await this.propertyRepo.findOne({
      where: { id: dto.propertyId, organizationId: orgId },
    });
    if (!property) throw new NotFoundException('Property not found in this organization');

    let unit: Unit | null = null;
    if (dto.unitId !== undefined) {
      unit = await this.unitRepo.findOne({
        where: { id: dto.unitId, propertyId: dto.propertyId, organizationId: orgId },
      });
      if (!unit) throw new NotFoundException('Unit not found on this property');
    }

    const uploaded = await this.docsignClient.uploadDocument(
      user,
      organization.uuid,
      file,
      property.uuid,
      unit?.uuid,
    );

    const document = this.documentRepo.create({
      docSignId: uploaded.id,
      organizationId: orgId,
      propertyId: dto.propertyId,
      unitId: dto.unitId ?? null,
      leaseId: null,
      originalName: uploaded.originalName,
      mimeType: uploaded.mimeType,
      fileSize: uploaded.fileSize,
      status: DocumentStatus.READY,
      uploadedById: user.id,
    });
    return this.documentRepo.save(document);
  }

  async findAll(orgId: number, propertyId?: number, unitId?: number): Promise<PropertyDocument[]> {
    return this.documentRepo.find({
      where: {
        organizationId: orgId,
        ...(propertyId !== undefined ? { propertyId } : {}),
        ...(unitId !== undefined ? { unitId } : {}),
      },
      order: { createdAt: 'DESC' },
    });
  }

  async findOne(orgId: number, documentId: number): Promise<PropertyDocument> {
    const document = await this.documentRepo.findOne({
      where: { id: documentId, organizationId: orgId },
    });
    if (!document) throw new NotFoundException('Document not found');
    return document;
  }

  async attachToLease(orgId: number, documentId: number, leaseId: number): Promise<PropertyDocument> {
    const document = await this.findOne(orgId, documentId);

    const lease = await this.leaseRepo.findOne({ where: { id: leaseId, organizationId: orgId } });
    if (!lease) throw new NotFoundException('Lease not found in this organization');

    if (document.unitId !== null && document.unitId !== lease.unitId) {
      throw new BadRequestException('Document belongs to a different unit than this lease');
    }

    document.leaseId = leaseId;
    return this.documentRepo.save(document);
  }
}
