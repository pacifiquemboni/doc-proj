import { SetMetadata } from '@nestjs/common';
import { OrgUserRole } from '../enums';

export const REQUIRED_ORG_ROLES_KEY = 'requiredOrgRoles';
export const OrgRoles = (...roles: OrgUserRole[]) =>
  SetMetadata(REQUIRED_ORG_ROLES_KEY, roles);
