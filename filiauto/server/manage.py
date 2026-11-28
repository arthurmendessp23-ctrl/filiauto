"""Local privileged bootstrap. Requires container access and the intended owner's email."""
import argparse
import os
from .config import load_profile
from .platform import Platform


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    from .sandbox_seed import BOOTSTRAP_EMAIL
    parser.add_argument("command", choices=["bootstrap","status"])
    parser.add_argument("--email", default=BOOTSTRAP_EMAIL)
    args = parser.parse_args()
    if "@" not in args.email:
        parser.error("Informe o e-mail verificado de Mendes.")
    profile = load_profile()
    os.environ.setdefault("FIRESTORE_EMULATOR_HOST", profile.firestore_host)
    repo = Platform(profile)
    try:
        if args.command=='status':
            print('Proprietário global já ativado: '+str(repo.owner_ref.get().exists))
            print('Destinatário de bootstrap preparado: '+str(repo.control.document('bootstrapRecipient').get().exists));return
        token = repo.bootstrap(args.email)
        print("Código de bootstrap válido por 15 minutos, restrito ao e-mail indicado.")
        print(token)
        print("Entre no painel, abra Segurança e conclua o cadastro do autenticador.")
    finally:
        repo.db.close()


if __name__ == "__main__":
    main()
