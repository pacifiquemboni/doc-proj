// import {
//   Column,
//   CreateDateColumn,
//   Entity,
//   Generated,
//   PrimaryGeneratedColumn,
//   Unique,
//   UpdateDateColumn,
// } from 'typeorm';
// import { SettingCategory } from '../../common/enums';

// @Entity('system_settings')
// @Unique(['category', 'value'])
// export class SystemSetting {
//   @PrimaryGeneratedColumn()
//   id!: number;

//   @Generated('uuid')
//   @Column({ unique: true })
//   uuid!: string;

//   @Column({ type: 'enum', enum: SettingCategory })
//   category!: SettingCategory;

//   @Column()
//   value!: string;

//   @Column()
//   label!: string;
//
//   @Column({ default: true })
//   isActive!: boolean;

//   @Column({ default: 0 })
//   sortOrder!: number;

//   @CreateDateColumn()
//   createdAt!: Date;

//   @UpdateDateColumn()
//   updatedAt!: Date;
// }
