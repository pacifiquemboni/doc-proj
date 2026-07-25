import {
  CanActivate,
  ExecutionContext,
  ForbiddenException,
  Injectable,
} from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { OrgUserRole } from '../enums';
import { User } from '../../users/entities/user.entity';
import { REQUIRED_ORG_ROLES_KEY } from '../decorators/org-roles.decorator';

@Injectable()
export class OrgRolesGuard implements CanActivate {
  constructor(private reflector: Reflector) {}

  canActivate(context: ExecutionContext): boolean {
    const requiredRoles = this.reflector.getAllAndOverride<OrgUserRole[]>(
      REQUIRED_ORG_ROLES_KEY,
      [context.getHandler(), context.getClass()],
    );
    if (!requiredRoles?.length) return true;

    const request = context.switchToHttp().getRequest();
    const user = request.user as User;
    const orgId = request.params?.orgId ?? request.body?.organizationId;

    const membership = user.organizationUsers?.find(
      (ou) => String(ou.organizationId) === String(orgId),
    );
    if (!membership || !requiredRoles.includes(membership.role)) {
      throw new ForbiddenException('Insufficient organization role');
    }
    return true;
  }
}
