import { create } from 'zustand';
import { persist } from 'zustand/middleware';

export const useAppearance = create(persist((set) => ({
  theme: 'standard',
  railVisible: true,
  setTheme: (theme) => set({ theme }),
  toggleRail: () => set((state) => ({ railVisible: !state.railVisible })),
}), {
  name: 'sln-wms-appearance',
  version: 1,
  migrate: (saved) => ({
    ...saved,
    theme: saved?.theme === 'modern' ? 'modern' : 'standard',
  }),
}));
