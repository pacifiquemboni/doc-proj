import { IsNotEmpty, IsOptional, IsString, MinLength } from 'class-validator';
import { ApiProperty, ApiPropertyOptional } from '@nestjs/swagger';

export class AcceptInvitationDto {
  @ApiProperty({ description: 'Invitation token received via email' })
  @IsString()
  @IsNotEmpty()
  token!: string;

  /** Required only when the invitee does not have an existing account */
  @ApiPropertyOptional({ description: 'Full name — required for new users' })
  @IsString()
  @IsOptional()
  name?: string;

  @ApiPropertyOptional({
    description: 'Password (min 8 chars) — required for new users',
    minLength: 8,
  })
  @IsString()
  @MinLength(8)
  @IsOptional()
  password?: string;

  @ApiPropertyOptional({
    description: 'Phone number — optional, stored on new accounts',
    example: '+250788000000',
  })
  @IsString()
  @IsOptional()
  phone?: string;
}
