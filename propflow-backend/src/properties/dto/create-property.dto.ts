import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import {
  IsEnum,
  IsNotEmpty,
  IsNumber,
  IsOptional,
  IsPositive,
  IsString,
} from 'class-validator';
import { Type } from 'class-transformer';
import { LeasingModel, PropertyType } from '../../common/enums';

export class CreatePropertyDto {
  @ApiProperty()
  @IsNotEmpty()
  @IsString()
  name!: string;

  @ApiProperty({ enum: PropertyType })
  @IsEnum(PropertyType)
  propertyType!: PropertyType;

  @ApiProperty({ enum: LeasingModel })
  @IsEnum(LeasingModel)
  leasingModel!: LeasingModel;

  @ApiProperty()
  @IsNotEmpty()
  @IsString()
  address!: string;

  @ApiProperty()
  @IsNotEmpty()
  @IsString()
  city!: string;

  @ApiPropertyOptional({
    description: 'Required when leasingModel is PREDEFINED_UNITS',
  })
  @IsOptional()
  @IsNumber()
  @IsPositive()
  @Type(() => Number)
  totalUnits?: number;

  @ApiPropertyOptional({
    description:
      'Total area in square metres. Required when leasingModel is AREA_ALLOCATION.',
  })
  @IsOptional()
  @IsNumber({ maxDecimalPlaces: 2 })
  @IsPositive()
  @Type(() => Number)
  totalArea?: number;

  @ApiPropertyOptional()
  @IsOptional()
  @IsString()
  description?: string;
}
