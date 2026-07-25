import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import {
  IsDateString,
  IsInt,
  IsNumber,
  IsOptional,
  IsString,
  Min,
} from 'class-validator';
import { Type } from 'class-transformer';

export class CreateInvoiceDto {
  @ApiProperty({ description: 'Lease ID this invoice belongs to' })
  @Type(() => Number)
  @IsInt()
  leaseId!: number;

  @ApiProperty()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  amount!: number;

  @ApiProperty({ example: '2025-02-01' })
  @IsDateString()
  dueDate!: string;

  @ApiProperty({ example: '2025-01-01' })
  @IsDateString()
  periodStart!: string;

  @ApiProperty({ example: '2025-01-31' })
  @IsDateString()
  periodEnd!: string;

  @ApiPropertyOptional()
  @IsOptional()
  @IsString()
  notes?: string;
}
