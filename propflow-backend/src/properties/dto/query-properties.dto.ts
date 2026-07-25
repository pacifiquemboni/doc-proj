import { ApiPropertyOptional } from '@nestjs/swagger';
import { IsEnum, IsOptional, IsString } from 'class-validator';
import { LeasingModel, PropertyStatus, PropertyType } from '../../common/enums';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';

export enum PropertySortBy {
  NAME = 'name',
  CITY = 'city',
  PROPERTY_TYPE = 'propertyType',
  LEASING_MODEL = 'leasingModel',
  STATUS = 'status',
  CREATED_AT = 'createdAt',
}

export class QueryPropertiesDto extends PaginationQueryDto {
  @ApiPropertyOptional({ enum: PropertyType })
  @IsOptional()
  @IsEnum(PropertyType)
  propertyType?: PropertyType;

  @ApiPropertyOptional({ enum: LeasingModel })
  @IsOptional()
  @IsEnum(LeasingModel)
  leasingModel?: LeasingModel;

  @ApiPropertyOptional({ enum: PropertyStatus })
  @IsOptional()
  @IsEnum(PropertyStatus)
  status?: PropertyStatus;

  @ApiPropertyOptional({ description: 'Organization ID filter (super admin only)' })
  @IsOptional()
  @IsString()
  organizationId?: string;

  @ApiPropertyOptional({ enum: PropertySortBy, default: PropertySortBy.CREATED_AT })
  @IsOptional()
  @IsEnum(PropertySortBy)
  sortBy?: PropertySortBy = PropertySortBy.CREATED_AT;
}
