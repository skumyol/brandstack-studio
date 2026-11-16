"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Dialog } from "radix-ui";
import { X } from "lucide-react";
import { BrandWordmark } from "@/components/BrandWordmark";

export function PublicHeader({ solid = false }: { solid?: boolean }) {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const accountHref = pathname === "/login" ? "/register" : "/login";
  useEffect(() => {
    const update = () => setScrolled(window.scrollY > 40);
    update();
    window.addEventListener("scroll", update, { passive: true });
    return () => window.removeEventListener("scroll", update);
  }, []);
  return <header className={`public-header${solid || scrolled ? " public-header-solid" : ""}`}>
    <nav className="editorial-container public-header-inner" aria-label="Studio entry">
      <Link href="/" aria-label="BrandStack Studio"><BrandWordmark /></Link>
      <div className="public-header-actions">
        <Link href={accountHref} className="public-login">{accountHref === "/register" ? "Register" : "Log in"}</Link>
        <Dialog.Root open={open} onOpenChange={setOpen}>
          <Dialog.Trigger className="public-menu-trigger" aria-label="Open menu"><span>Menu</span><span className="menu-lines" aria-hidden="true"><i /><i /><i /></span></Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="public-menu-overlay" />
            <Dialog.Content className="public-menu-panel" aria-describedby={undefined}>
              <Dialog.Title className="public-menu-title">Studio menu</Dialog.Title>
              <Dialog.Close className="public-menu-close" aria-label="Close menu"><X size={26} strokeWidth={1.5} /></Dialog.Close>
              <nav aria-label="Explore BrandStack">
                <Link href="/#studio" onClick={() => setOpen(false)}>The studio</Link>
                <Link href="/#process" onClick={() => setOpen(false)}>The process</Link>
                <Link href="/#handover" onClick={() => setOpen(false)}>Handover</Link>
                <Link href="/login" aria-current={pathname === "/login" ? "page" : undefined} onClick={() => setOpen(false)}>Log in</Link>
                <Link href="/register" aria-current={pathname === "/register" ? "page" : undefined} onClick={() => setOpen(false)}>Create account</Link>
              </nav>
              <p className="public-menu-note">BrandStack Studio<br />For brand strategists.</p>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>
      </div>
    </nav>
  </header>;
}
