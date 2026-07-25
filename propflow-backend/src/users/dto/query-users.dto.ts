import { ApiPropertyOptional } from '@nestjs/swagger';
import { Transform, Type } from 'class-transformer';
import { IsBoolean, IsEnum, IsInt, IsOptional, Min } from 'class-validator';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';
import { OrgUserRole, SystemRole } from '../../common/enums';

export enum UserSortBy {
  NAME = 'name',
  EMAIL = 'email',
  CREATED_AT = 'createdAt',
  IS_ACTIVE = 'isActive',
  SYSTEM_ROLE = 'systemRole',
}

export class QueryUsersDto extends PaginationQueryDto {
  @ApiPropertyOptional({
    enum: SystemRole,
    description: 'Filter by system-level role (SUPER_ADMIN or USER)',
  })
  @IsOptional()
  @IsEnum(SystemRole)
  systemRole?: SystemRole;

  @ApiPropertyOptional({
    enum: OrgUserRole,
    description: 'Filter users who hold this role in any organization',
  })
  @IsOptional()
  @IsEnum(OrgUserRole)
  orgRole?: OrgUserRole;

  @ApiPropertyOptional({
    description: 'Filter users who are members of this organization (by id)',
  })
  @IsOptional()
  @Type(() => Number)
  @IsInt()
  @Min(1)
  organizationId?: number;

  @ApiPropertyOptional({ description: 'Filter by active / inactive status' })
  @IsOptional()
  @Transform(({ value }) => {
    if (value === 'true' || value === true || value === 1 || value === '1')
      return true;
    if (value === 'false' || value === false || value === 0 || value === '0')
      return false;
    return undefined;
  })
  @IsBoolean()
  isActive?: boolean;

  @ApiPropertyOptional({
    description: 'Filter users created on or after this date (ISO 8601)',
    example: '2024-01-01',
  })
  @IsOptional()
  dateFrom?: string;

  @ApiPropertyOptional({
    description: 'Filter users created on or before this date (ISO 8601)',
    example: '2024-12-31',
  })
  @IsOptional()
  dateTo?: string;

  @ApiPropertyOptional({
    enum: UserSortBy,
    default: UserSortBy.CREATED_AT,
    description: 'Field to sort by',
  })
  @IsOptional()
  @IsEnum(UserSortBy)
  sortBy?: UserSortBy = UserSortBy.CREATED_AT;
}
