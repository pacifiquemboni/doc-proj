import { OrgUserRole } from '../enums';

export const Permission = {
  MANAGE_PROPERTIES: 'manage_properties',
  MANAGE_UNITS: 'manage_units',
  MANAGE_TENANTS: 'manage_tenants',
  MANAGE_LEASES: 'manage_leases',
  MANAGE_DOCUMENTS: 'manage_documents',
  MANAGE_PAYMENTS: 'manage_payments',
  VIEW_REPORTS: 'view_reports',
  MANAGE_MAINTENANCE: 'manage_maintenance',
  ASSIGN_TASKS: 'assign_tasks',
  VIEW_OWN_DATA: 'view_own_data',
} as const;

export type PermissionKey = (typeof Permission)[keyof typeof Permission];

export const ROLE_PERMISSIONS: Record<OrgUserRole, PermissionKey[]> = {
  [OrgUserRole.OWNER]: Object.values(Permission) as PermissionKey[],
  [OrgUserRole.MANAGER]: [
    Permission.MANAGE_PROPERTIES,
    Permission.MANAGE_UNITS,
    Permission.MANAGE_TENANTS,
    Permission.MANAGE_LEASES,
    Permission.MANAGE_DOCUMENTS,
    Permission.MANAGE_PAYMENTS,
    Permission.MANAGE_MAINTENANCE,
    Permission.ASSIGN_TASKS,
  ],
  [OrgUserRole.TENANT]: [Permission.VIEW_OWN_DATA],
  [OrgUserRole.MAINTENANCE]: [Permission.MANAGE_MAINTENANCE],
};
