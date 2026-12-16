import os
import shutil
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

# from ..support.base_models import
from ..support.file_handler import FileHandler, safe_segment
from ..support.globals import log
from ..support.guest import require_non_guest, user_folder

router = APIRouter(prefix="/workspaces", tags=["Upload Methods"])

_EXODUS_SIGNATURES = (b"CDF", b"\x89HDF\r\n\x1a\n")  # netCDF-3 and netCDF-4
_TEXT_CONTROLS = b"\t\n\r\f\x1a\x1b"  # 0x1a: end-of-file mark of DOS-style CAM programs


def _is_text_or_exodus(head: bytes) -> bool:
    """From the first bytes of a file: text (meshes, decks, toolpaths) has no other control characters."""
    return head.startswith(_EXODUS_SIGNATURES) or not any(b < 0x20 and b not in _TEXT_CONTROLS for b in head)


@router.post(
    "/{model_name}/{model_folder_name}/files", operation_id="upload_files", dependencies=[Depends(require_non_guest)]
)
async def upload_files(
    model_name: str,
    model_folder_name: str = "Default",
    request: Request = "",
    files: List[UploadFile] = File(...),
) -> str:
    """Upload files (mesh, input deck, material, ...) into a model folder, text or Exodus only. Returns the name of
    an uploaded `.txt` point mesh (recognized by its `header: x y` line), or "" if there is none."""

    for file in files:
        head = file.file.read(1024)
        await file.seek(0)
        if not _is_text_or_exodus(head):
            log.warning("Invalid file type of %s", file.filename)
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"{file.filename} is neither a text file nor an Exodus file",
            )

    username = user_folder(request)

    localpath = FileHandler.get_local_model_folder_path(username, model_name, model_folder_name)

    if not os.path.exists(localpath):
        os.makedirs(localpath)

    meshfile_name = ""
    for file in files:
        safe_segment(file.filename)
        file_location = localpath + f"/{file.filename}"
        with open(file_location, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
        if file.filename.endswith(".txt"):
            line_id = 0
            # check if file contains header
            with open(file_location) as f:
                for line in f:
                    line_id += 1
                    if line_id == 10:
                        break
                    if line.startswith("header: x y "):
                        meshfile_name = file.filename
                        break

    return meshfile_name


@router.put(
    "/{model_name}/{model_folder_name}/input-deck",
    operation_id="write_input_file",
    dependencies=[Depends(require_non_guest)],
)
def write_input_file(
    model_name: str,
    input_string: str,
    model_folder_name: str = "Default",
    request: Request = "",
):
    """Overwrite the model folder's input deck (`<model>.yaml`) with `input_string`, e.g. after editing it in the
    text view."""
    username = user_folder(request)

    with open(
        FileHandler.get_local_model_folder_path(username, model_name, model_folder_name) + "/" + model_name + ".yaml",
        "w",
        encoding="UTF-8",
    ) as file:
        file.write(input_string)

    log.info("%s-InputFile has been saved", model_name)
