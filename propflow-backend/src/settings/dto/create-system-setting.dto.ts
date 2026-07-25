import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import {
  IsBoolean,
  IsInt,
  IsNotEmpty,
  IsOptional,
  IsString,
  Min,
} from 'class-validator';
import { Type } from 'class-transformer';

export class CreateSystemSettingDto {
  @ApiProperty({
    example: 'MONTHLY',
    description: 'Unique identifier stored on units',
  })
  @IsNotEmpty()
  @IsString()
  value!: string;

  @ApiProperty({
    example: 'Monthly',
    description: 'Human-readable label shown in the UI',
  })
  @IsNotEmpty()
  @IsString()
  label!: string;

  @ApiPropertyOptional({ default: true })
  @IsOptional()
  @IsBoolean()
  isActive?: boolean;

  @ApiPropertyOptional({
    default: 0,
    description: 'Position in sorted dropdown lists',
  })
  @IsOptional()
  @Type(() => Number)
  @IsInt()
  @Min(0)
  sortOrder?: number;
}
