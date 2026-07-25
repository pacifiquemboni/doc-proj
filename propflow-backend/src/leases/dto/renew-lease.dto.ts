import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import { IsDateString, IsNumber, IsOptional, Min } from 'class-validator';
import { Type } from 'class-transformer';

export class RenewLeaseDto {
  @ApiProperty({ description: 'New end date for the renewed lease', example: '2026-12-31' })
  @IsDateString()
  newEndDate!: string;

  @ApiPropertyOptional({ description: 'Updated rent amount (optional — keeps existing if omitted)' })
  @IsOptional()
  @Type(() => Number)
  @IsNumber()
  @Min(0)
  rentAmount?: number;
}
