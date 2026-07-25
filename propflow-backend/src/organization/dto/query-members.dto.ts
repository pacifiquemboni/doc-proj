import { ApiPropertyOptional } from '@nestjs/swagger';
import { IsEnum, IsOptional } from 'class-validator';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';
import { OrgUserRole, OrgUserStatus } from '../../common/enums';

export enum MemberSortBy {
  NAME = 'name',
  EMAIL = 'email',
  ROLE = 'role',
  STATUS = 'status',
  JOINED_AT = 'joinedAt',
}

export class QueryMembersDto extends PaginationQueryDto {
  @ApiPropertyOptional({
    enum: OrgUserRole,
    description: 'Filter by member role',
  })
  @IsOptional()
  @IsEnum(OrgUserRole)
  role?: OrgUserRole;

  @ApiPropertyOptional({
    enum: OrgUserStatus,
    description: 'Filter by membership status',
  })
  @IsOptional()
  @IsEnum(OrgUserStatus)
  status?: OrgUserStatus;

  @ApiPropertyOptional({
    description: 'Filter members who joined on or after this date (ISO 8601)',
    example: '2024-01-01',
  })
  @IsOptional()
  dateFrom?: string;

  @ApiPropertyOptional({
    description: 'Filter members who joined on or before this date (ISO 8601)',
    example: '2024-12-31',
  })
  @IsOptional()
  dateTo?: string;

  @ApiPropertyOptional({
    enum: MemberSortBy,
    default: MemberSortBy.JOINED_AT,
    description: 'Field to sort by',
  })
  @IsOptional()
  @IsEnum(MemberSortBy)
  sortBy?: MemberSortBy = MemberSortBy.JOINED_AT;
}
