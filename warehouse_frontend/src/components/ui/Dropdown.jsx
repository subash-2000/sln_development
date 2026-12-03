import React, { useState, useRef, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { twMerge } from 'tailwind-merge';

const Dropdown = ({ trigger, children, align = 'right', className, closeOnClick = true, floating = false }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [anchor, setAnchor] = useState(null);
  const menuRef = useRef(null);
  const containerRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target) && !menuRef.current?.contains(event.target)) {
        setIsOpen(false);
      }
    };
    const close = (event) => {
      if (!(event?.target instanceof Node && menuRef.current?.contains(event.target))) setIsOpen(false);
    };
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setIsOpen(false);
        containerRef.current?.querySelector('button')?.focus();
      }
    };
    if (isOpen && floating) {
      window.addEventListener('resize', close);
      window.addEventListener('scroll', close, true);
      document.addEventListener('keydown', handleEscape);
    }
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('resize', close);
      window.removeEventListener('scroll', close, true);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [isOpen, floating]);

  const menu = isOpen && (
    <div
      ref={menuRef}
      className={twMerge(
        'w-56 rounded-md bg-white shadow-lg ring-1 ring-gray-200',
        floating ? 'fixed z-[60]' : 'absolute z-50 mt-2',
        !floating && (align === 'right' ? 'right-0' : 'left-0')
      )}
      style={floating && anchor ? {
        left: Math.max(8, Math.min(align === 'right' ? anchor.right - 224 : anchor.left, window.innerWidth - 232)),
        top: anchor.bottom + 6,
        maxHeight: window.innerHeight - anchor.bottom - 14,
        ...(window.innerHeight - anchor.bottom < 220 && {
          top: 'auto',
          bottom: window.innerHeight - anchor.top + 6,
          maxHeight: anchor.top - 14,
        }),
        overflowY: 'auto',
      } : undefined}
    >
      <div className="py-1" role="menu" aria-orientation="vertical">
        {closeOnClick ? React.Children.map(children, (child) => (
          React.isValidElement(child) ? React.cloneElement(child, {
            onClick: (event) => {
              child.props.onClick?.(event);
              setIsOpen(false);
            },
          }) : child
        )) : children}
      </div>
    </div>
  );

  return (
    <div className={twMerge('relative inline-block text-left', className)} ref={containerRef}>
      <div onClick={() => {
        if (floating) setAnchor(containerRef.current.getBoundingClientRect());
        setIsOpen(!isOpen);
      }} className="cursor-pointer">
        {trigger}
      </div>
      {floating ? createPortal(menu, document.body) : menu}
    </div>
  );
};

const DropdownItem = ({ children, onClick, className, variant = 'default' }) => {
  const variants = {
    default: 'text-gray-700 hover:bg-gray-100',
    danger: 'text-red-600 hover:bg-red-50',
  };

  return (
    <button
      type="button"
      className={twMerge(
        'block w-full text-left px-4 py-2 text-sm transition-colors',
        variants[variant],
        className
      )}
      role="menuitem"
      onClick={onClick}
    >
      {children}
    </button>
  );
};

Dropdown.Item = DropdownItem;

export default Dropdown;
