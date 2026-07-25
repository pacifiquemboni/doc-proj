import { ApiPropertyOptional } from '@nestjs/swagger';
import { IsEnum, IsOptional } from 'class-validator';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';
import { OrgStatus, OrgType } from '../../common/enums';

export enum OrgSortBy {
  NAME = 'name',
  STATUS = 'status',
  TYPE = 'type',
  CREATED_AT = 'createdAt',
}

export class QueryOrganizationsDto extends PaginationQueryDto {
  @ApiPropertyOptional({
    enum: OrgStatus,
    description: 'Filter by organization status',
  })
  @IsOptional()
  @IsEnum(OrgStatus)
  status?: OrgStatus;

  @ApiPropertyOptional({
    enum: OrgType,
    description: 'Filter by organization type',
  })
  @IsOptional()
  @IsEnum(OrgType)
  type?: OrgType;

  @ApiPropertyOptional({
    description:
      'Filter organizations created on or after this date (ISO 8601)',
    example: '2024-01-01',
  })
  @IsOptional()
  dateFrom?: string;

  @ApiPropertyOptional({
    description:
      'Filter organizations created on or before this date (ISO 8601)',
    example: '2024-12-31',
  })
  @IsOptional()
  dateTo?: string;

  @ApiPropertyOptional({
    enum: OrgSortBy,
    default: OrgSortBy.CREATED_AT,
    description: 'Field to sort by',
  })
  @IsOptional()
  @IsEnum(OrgSortBy)
  sortBy?: OrgSortBy = OrgSortBy.CREATED_AT;
}
