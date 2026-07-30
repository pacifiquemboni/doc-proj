import { Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { JwtModule } from '@nestjs/jwt';
import { PropertyDocument } from './entities/document.entity';
import { Organization } from '../organization/entities/organization.entity';
import { Property } from '../properties/entities/property.entity';
import { Unit } from '../units/entities/unit.entity';
import { Lease } from '../leases/entities/lease.entity';
import { DocumentsService } from './documents.service';
import { DocumentsController } from './documents.controller';
import { DocsignClientService } from './docsign-client.service';
import { DocumentsKafkaController } from './kafka/documents-kafka.controller';
import { LeasesModule } from '../leases/leases.module';

@Module({
  imports: [
    TypeOrmModule.forFeature([PropertyDocument, Organization, Property, Unit, Lease]),
    JwtModule.register({}),
    LeasesModule,
  ],
  controllers: [DocumentsController, DocumentsKafkaController],
  providers: [DocumentsService, DocsignClientService],
  exports: [DocumentsService],
})
export class DocumentsModule {}
