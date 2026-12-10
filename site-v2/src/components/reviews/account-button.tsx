"use client";

import { useEffect, useState } from "react";
import { SIGN_UP, signInHref, signOut, useAccount } from "./use-account";

type Labels = { signIn: string; signUp: string; signOut: string };

export function AccountButton({ labels }: { labels: Labels }) {
  const [account] = useAccount();
  const [here, setHere] = useState("/");
  useEffect(() => { setHere(location.pathname); }, []);
  if (account === null) return <span className="account-slot" aria-hidden="true" />;
  if (account.signedIn) {
    return (
      <span className="account-slot">
        <span className="account-name" title={account.name ?? ""}>{account.name}</span>
        <button type="button" className="account-link" onClick={signOut}>{labels.signOut}</button>
      </span>
    );
  }
  return (
    <span className="account-slot">
      <a className="account-link" href={signInHref(here)}>{labels.signIn}</a>
      <a className="account-cta" href={SIGN_UP}>{labels.signUp}</a>
    </span>
  );
}
