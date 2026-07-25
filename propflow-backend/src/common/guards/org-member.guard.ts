import {
  CanActivate,
  ExecutionContext,
  ForbiddenException,
  Injectable,
  UnauthorizedException,
} from '@nestjs/common';
import { User } from '../../users/entities/user.entity';
import { OrgUserStatus, SystemRole } from '../enums';

/**
 * Guard 2 + 3 from the authorization pipeline:
 *  - Reads orgId from request params
 *  - Confirms the authenticated user is an ACTIVE member of that org
 *    (uses organizationUsers pre-loaded by JwtStrategy — no extra DB query)
 *  - Attaches the resolved OrganizationUser to request.orgUser
 */
@Injectable()
export class OrgMemberGuard implements CanActivate {
  canActivate(context: ExecutionContext): boolean {
    const request = context.switchToHttp().getRequest();
    const user: User = request.user;

    if (!user) throw new UnauthorizedException();

    // Super admins manage the platform and are never org members — let them through
    if (user.systemRole === SystemRole.SUPER_ADMIN) return true;

    const orgId = Number(request.params?.orgId);
    if (!orgId) return true; // route has no :orgId — skip

    const orgUser = user.organizationUsers?.find(
      (ou) => ou.organizationId === orgId,
    );

    if (!orgUser) {
      throw new ForbiddenException('You are not a member of this organization');
    }

    if (orgUser.status !== OrgUserStatus.ACTIVE) {
      throw new ForbiddenException(
        'Your membership in this organization is not active',
      );
    }

    // Attach resolved org context — PermissionsGuard reads this
    request.orgUser = orgUser;
    return true;
  }
}
