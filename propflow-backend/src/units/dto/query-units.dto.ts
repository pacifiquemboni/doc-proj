import { ApiPropertyOptional } from '@nestjs/swagger';
import { Type } from 'class-transformer';
import {
  IsEnum,
  IsNumber,
  IsOptional,
  IsPositive,
  IsString,
  Min,
} from 'class-validator';
import { UnitStatus } from '../../common/enums';
import { PaginationQueryDto } from '../../common/dto/pagination-query.dto';

export class QueryUnitsDto extends PaginationQueryDto {
  @ApiPropertyOptional({ enum: UnitStatus })
  @IsOptional()
  @IsEnum(UnitStatus)
  status?: UnitStatus;

  @ApiPropertyOptional({ description: 'Filter by unit category ID' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @IsPositive()
  unitCategoryId?: number;

  @ApiPropertyOptional({ description: 'Filter by propertyId (when querying across org)' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  propertyId?: number;

  @ApiPropertyOptional({ description: 'Minimum base rent' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  minRent?: number;

  @ApiPropertyOptional({ description: 'Maximum base rent' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  maxRent?: number;

  @ApiPropertyOptional({
    description: 'Sort by: unitNumber | baseRent | createdAt',
    default: 'createdAt',
  })
  @IsOptional()
  @IsString()
  sortBy?: string = 'createdAt';
}
