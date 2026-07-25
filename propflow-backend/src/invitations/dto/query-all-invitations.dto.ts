import { ApiPropertyOptional } from '@nestjs/swagger';
import { Type } from 'class-transformer';
import { IsEnum, IsInt, IsOptional, Min } from 'class-validator';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';
import { InvitationStatus, OrgUserRole } from '../../common/enums';

export enum InvitationSortBy {
  EMAIL = 'email',
  ROLE = 'role',
  STATUS = 'status',
  CREATED_AT = 'createdAt',
  EXPIRES_AT = 'expiresAt',
}

export class QueryAllInvitationsDto extends PaginationQueryDto {
  @ApiPropertyOptional({
    description: 'Filter by organization id',
  })
  @IsOptional()
  @Type(() => Number)
  @IsInt()
  @Min(1)
  organizationId?: number;

  @ApiPropertyOptional({
    enum: InvitationStatus,
    description: 'Filter by invitation status',
  })
  @IsOptional()
  @IsEnum(InvitationStatus)
  status?: InvitationStatus;

  @ApiPropertyOptional({
    enum: OrgUserRole,
    description: 'Filter by the role the invitation was sent for',
  })
  @IsOptional()
  @IsEnum(OrgUserRole)
  role?: OrgUserRole;

  @ApiPropertyOptional({
    description: 'Filter invitations sent on or after this date (ISO 8601)',
    example: '2024-01-01',
  })
  @IsOptional()
  dateFrom?: string;

  @ApiPropertyOptional({
    description: 'Filter invitations sent on or before this date (ISO 8601)',
    example: '2024-12-31',
  })
  @IsOptional()
  dateTo?: string;

  @ApiPropertyOptional({
    enum: InvitationSortBy,
    default: InvitationSortBy.CREATED_AT,
    description: 'Field to sort by',
  })
  @IsOptional()
  @IsEnum(InvitationSortBy)
  sortBy?: InvitationSortBy = InvitationSortBy.CREATED_AT;
}
