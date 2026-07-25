import {
  Body,
  Controller,
  Get,
  Param,
  ParseIntPipe,
  Patch,
  Post,
  Query,
  UploadedFile,
  UseGuards,
  UseInterceptors,
} from '@nestjs/common';
import { FileInterceptor } from '@nestjs/platform-express';
import { ApiBearerAuth, ApiConsumes, ApiOperation, ApiTags } from '@nestjs/swagger';
import { DocumentsService } from './documents.service';
import { UploadDocumentDto } from './dto/upload-document.dto';
import { AttachLeaseDto } from './dto/attach-lease.dto';
import { JwtAuthGuard } from '../auth/guards/jwt-auth.guard';
import { OrgMemberGuard } from '../common/guards/org-member.guard';
import { PermissionsGuard } from '../common/guards/permissions.guard';
import { RequirePermission } from '../common/decorators/require-permission.decorator';
import { CurrentUser } from '../common/decorators/current-user.decorator';
import { User } from '../users/entities/user.entity';
import { Permission } from '../common/constants/permissions';

@ApiTags('documents')
@ApiBearerAuth()
@UseGuards(JwtAuthGuard, OrgMemberGuard, PermissionsGuard)
@Controller('organizations/:orgId/documents')
export class DocumentsController {
  constructor(private readonly documentsService: DocumentsService) {}

  @Post()
  @RequirePermission(Permission.MANAGE_DOCUMENTS)
  @UseInterceptors(FileInterceptor('file'))
  @ApiConsumes('multipart/form-data')
  @ApiOperation({ summary: 'Upload a document for a property (and optionally a unit)' })
  upload(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Body() dto: UploadDocumentDto,
    @UploadedFile() file: Express.Multer.File,
    @CurrentUser() user: User,
  ) {
    return this.documentsService.upload(orgId, dto, file, user);
  }

  @Get()
  @RequirePermission(Permission.MANAGE_DOCUMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'List documents — filterable by propertyId/unitId' })
  findAll(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Query('propertyId') propertyId?: string,
    @Query('unitId') unitId?: string,
  ) {
    return this.documentsService.findAll(
      orgId,
      propertyId ? Number(propertyId) : undefined,
      unitId ? Number(unitId) : undefined,
    );
  }

  @Get(':documentId')
  @RequirePermission(Permission.MANAGE_DOCUMENTS, Permission.VIEW_OWN_DATA)
  @ApiOperation({ summary: 'Get a single document' })
  findOne(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('documentId', ParseIntPipe) documentId: number,
  ) {
    return this.documentsService.findOne(orgId, documentId);
  }

  @Patch(':documentId/attach-lease')
  @RequirePermission(Permission.MANAGE_DOCUMENTS)
  @ApiOperation({ summary: 'Attach an already-uploaded document to a lease' })
  attachToLease(
    @Param('orgId', ParseIntPipe) orgId: number,
    @Param('documentId', ParseIntPipe) documentId: number,
    @Body() dto: AttachLeaseDto,
  ) {
    return this.documentsService.attachToLease(orgId, documentId, dto.leaseId);
  }
}
