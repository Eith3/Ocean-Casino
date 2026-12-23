import { CasinoProvider, useCasino } from "@/store";
import { Shell } from "@/shell";
import { CaseOpen, Cases, Lobby, Profile } from "@/screens";
import { Crash, Scratch, Slots } from "@/games";
import { Upgrade } from "@/upgrade";
import { Admin } from "@/admin";

function Stage() {
  const { status, screen, toast } = useCasino();
  return (
    <>
      {status === "loading" && (
        <div className="full-msg">
          <div>
            <div className="spinner" />
            <p className="t">Ocean Casino</p>
          </div>
        </div>
      )}
      {status === "auth_error" && (
        <div className="full-msg">
          <div>
            <p className="t">Нужен вход</p>
            <p>Открой миниапп через кнопку в боте казино.</p>
          </div>
        </div>
      )}
      {status === "ready" && (
        <Shell>
          {screen.id === "lobby" && <Lobby />}
          {screen.id === "cases" && <Cases />}
          {screen.id === "caseopen" && <CaseOpen />}
          {screen.id === "slots" && <Slots />}
          {screen.id === "crash" && <Crash />}
          {screen.id === "scratch" && <Scratch />}
          {screen.id === "profile" && <Profile />}
          {screen.id === "admin" && <Admin />}
          {screen.id === "upgrade" && <Upgrade />}
        </Shell>
      )}
      {toast && <div className="toast rise-in">{toast}</div>}
    </>
  );
}

export function CasinoApp() {
  return (
    <CasinoProvider>
      <Stage />
    </CasinoProvider>
  );
}
