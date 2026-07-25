import { IsEmail, IsEnum, IsNotEmpty } from 'class-validator';
import { ApiProperty } from '@nestjs/swagger';
import { OrgUserRole } from '../../common/enums';

export class InviteUserDto {
  @ApiProperty()
  @IsEmail()
  email!: string;

  @ApiProperty({ enum: OrgUserRole })
  @IsEnum(OrgUserRole)
  role!: OrgUserRole;
}
