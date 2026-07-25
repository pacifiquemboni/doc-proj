import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import {
  IsNotEmpty,
  IsNumber,
  IsOptional,
  IsPositive,
  IsString,
  Min,
} from 'class-validator';
import { Type } from 'class-transformer';

export class CreateUnitDto {
  @ApiProperty()
  @IsNotEmpty()
  @IsString()
  unitNumber!: string;

  @ApiPropertyOptional()
  @IsOptional()
  @IsString()
  floor?: string;

  @ApiPropertyOptional()
  @IsOptional()
  @IsString()
  description?: string;

  @ApiPropertyOptional({ description: 'ID of the org-defined unit category' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @IsPositive()
  unitCategoryId?: number;

  @ApiProperty({
    description: 'Billing cycle for this unit (e.g. Daily, Weekly, Monthly)',
  })
  @IsNotEmpty()
  @IsString()
  paymentFrequency!: string;

  @ApiPropertyOptional({ description: 'Size in square meters' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  size?: number;

  @ApiPropertyOptional({ description: 'Default rent amount for this unit' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  baseRent?: number;
}
