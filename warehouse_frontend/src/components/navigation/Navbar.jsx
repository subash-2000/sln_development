import React from 'react';
import { Bell, User, LogOut, ChevronDown } from 'lucide-react';
import { useAuthStore } from '../../store/auth.store';
import { useAuth } from '../../hooks/use-auth';
import ModernNavigation from './ModernNavigation';
import TopMenu from './TopMenu';

const Navbar = ({ modern }) => {
  const { user } = useAuthStore();
  const { logout } = useAuth();
  
  return (
    <div data-workspace-navbar className={`flex flex-col border-b sticky top-0 z-20 ${modern ? 'modern-header border-slate-200/80 bg-white/80 backdrop-blur-md' : 'bg-white border-gray-200'}`}>
      <header className={modern
        ? 'modern-header-grid min-h-14 px-3 sm:px-6'
        : 'flex min-h-14 flex-wrap items-center gap-x-4 px-3 sm:px-6 xl:flex-nowrap'
      }>
        {/* Left side: Logo & Brand */}
        <div className={modern ? 'flex min-w-0 items-center whitespace-nowrap' : 'flex shrink-0 items-center whitespace-nowrap'}>
          <div className="flex items-center space-x-2">
            <div className="w-8 h-8 bg-primary-600 rounded-lg flex items-center justify-center text-white font-bold">W</div>
            <span className="font-bold text-lg text-gray-900 tracking-tight">SLN WMS</span>
          </div>
        </div>

        {!modern && (
          <div className="order-last min-w-0 basis-full xl:order-none xl:flex-1 xl:basis-auto">
            <TopMenu />
          </div>
        )}

        {/* Right side: User & Notifications */}
        <div className={modern ? 'modern-controls flex items-center gap-2' : 'ml-auto flex shrink-0 items-center space-x-2'}>
          {modern && <ModernNavigation.Search />}
          <button className={`p-2 text-gray-400 hover:bg-gray-50 rounded-lg relative ${modern ? 'hidden sm:block' : ''}`}>
            <Bell size={18} />
            <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-red-500 rounded-full border-2 border-white"></span>
          </button>

          <div className={modern ? "hidden h-6 w-px bg-gray-200 sm:block" : "h-6 w-px bg-gray-200 mx-2"} />

          <div className="relative group">
            <button className="flex items-center space-x-3 p-1 rounded-lg hover:bg-gray-50 transition-all">
              <div className="h-8 w-8 bg-primary-100 text-primary-700 rounded-lg flex items-center justify-center font-bold text-xs">
                {(user?.full_name || user?.username || 'U').charAt(0).toUpperCase()}
              </div>
              <div className={modern ? 'hidden' : 'mr-2 hidden text-left sm:block xl:hidden 2xl:block'}>
                <p className="text-xs font-bold text-gray-900 leading-tight">{user?.full_name || user?.username || 'User'}</p>
                <p className="text-[10px] text-gray-500 uppercase tracking-tight font-medium">
                  {user?.is_superuser ? 'Super Admin' : (user?.roles?.[0] || 'Member')}
                </p>
              </div>
              <ChevronDown size={12} className="text-gray-400" />
            </button>
            
            {/* User Dropdown */}
            <div className="absolute right-0 mt-1 w-48 bg-white border border-gray-100 rounded-xl shadow-lg py-1 opacity-0 group-hover:opacity-100 invisible group-hover:visible transition-all duration-200 z-50">
              <a href="#profile" className="flex items-center px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">
                <User size={14} className="mr-3 text-gray-400" /> Profile
              </a>
              <button 
                onClick={logout}
                className="w-full flex items-center px-4 py-2 text-sm text-red-600 hover:bg-red-50"
              >
                <LogOut size={14} className="mr-3" /> Sign out
              </button>
            </div>
          </div>
        </div>
      </header>

    </div>
  );
};

export default Navbar;
