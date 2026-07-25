import {
  CanActivate,
  ExecutionContext,
  ForbiddenException,
  Injectable,
} from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import { OrganizationUser } from '../../organization/entities/organization-user.entity';
import { REQUIRED_PERMISSIONS_KEY } from '../decorators/require-permission.decorator';
import { PermissionKey, ROLE_PERMISSIONS } from '../constants/permissions';
import { User } from '../../users/entities/user.entity';
import { SystemRole } from '../enums';

/**
 * Guard 4 — checks that the resolved role (from request.orgUser) holds
 * at least ONE of the permissions listed by @RequirePermission().
 * OR semantics: the user passes if their role satisfies any required permission.
 *
 * Must run AFTER OrgMemberGuard (depends on request.orgUser being set).
 * If no @RequirePermission() decorator is present, any active org member passes.
 */
@Injectable()
export class PermissionsGuard implements CanActivate {
  constructor(private readonly reflector: Reflector) {}

  canActivate(context: ExecutionContext): boolean {
    const required = this.reflector.getAllAndOverride<PermissionKey[]>(
      REQUIRED_PERMISSIONS_KEY,
      [context.getHandler(), context.getClass()],
    );

    if (!required?.length) return true;

    const request = context.switchToHttp().getRequest();

    // Super admins bypass all permission checks
    const user: User = request.user;
    if (user?.systemRole === SystemRole.SUPER_ADMIN) return true;

    const orgUser: OrganizationUser = request.orgUser;

    if (!orgUser) {
      throw new ForbiddenException('Organization context is missing');
    }

    const userPermissions = ROLE_PERMISSIONS[orgUser.role] ?? [];
    const hasPermission = required.some((p) => userPermissions.includes(p));

    if (!hasPermission) {
      throw new ForbiddenException(
        `Your role does not have the required permission for this action`,
      );
    }

    return true;
  }
}
