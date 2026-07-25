import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';
import { IsInt, IsOptional } from 'class-validator';
import { Type } from 'class-transformer';

export class UploadDocumentDto {
  @ApiProperty({ description: 'Property this document belongs to' })
  @Type(() => Number)
  @IsInt()
  propertyId!: number;

  @ApiPropertyOptional({ description: 'Unit this document belongs to, if any' })
  @IsOptional()
  @Type(() => Number)
  @IsInt()
  unitId?: number;
}
