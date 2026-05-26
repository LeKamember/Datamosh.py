import sys
import subprocess
import tempfile
import json
import os

def get_keyframe(video):
    cmd = [
        "ffprobe", "-select_streams", "v", "-show_frames",
        "-show_entries", "frame=key_frame,best_effort_timestamp_time",
        "-of", "json",
        video
        ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    keyframe = []
    for i in range(len(data["frames"])):
        f = data["frames"][i]
        if f["key_frame"] == 1:
            keyframe.append((i,float(f["best_effort_timestamp_time"])))
    return keyframe

def merge_binary(output_file, input_files):
    with open(output_file, 'wb') as outfile:
        for fname in input_files:
            with open(fname, 'rb') as infile:
                while True:
                    chunk = infile.read(4096)
                    if not chunk:
                        break
                    outfile.write(chunk)
            os.remove(fname)

#region argv
if len(sys.argv)<=1:
    print(sys.argv[0]+" INPUT_FILE [OUT_FILE]")
    sys.exit(1)

input_file = sys.argv[1]
output_file = ""
if len(sys.argv)<=2:
    name,ex = os.path.splitext(os.path.basename(sys.argv[1]))
    output_file = "MOSH_"+name+".mp4"
else:
    output_file = sys.argv[2]
#endregion

with tempfile.TemporaryDirectory() as tmp:
    #region init files
    dir_frames = os.path.join(tmp,"frames")
    os.mkdir(dir_frames)
    merged_frame_path = os.path.join(tmp,"merged.avi")
    merged_frame_file = open(merged_frame_path, 'wb')
    #endregion

    #region Create a low Iframe video
    low_iframe_path = os.path.join(tmp, "lowiframe.avi")
    cmd = [
        "ffmpeg", "-i", input_file,
        "-vcodec", "libxvid",
        "-g", "9999", "-keyint_min", "9999", "-sc_threshold", "0",
        "-q:v", "1", "-qmin", "1", "-qmax", "1",
        "-flags", "qpel+mv4", "-an", "-y",
        low_iframe_path
    ]
    subprocess.run(cmd, check=True)
    #endregion

    #region Getting the I-frame timestamps
    print("Getting the I-frame timestamps...")
    keyframes = get_keyframe(low_iframe_path)
    keyframes.append(None)
    #endregion

    #region delete I-frames (replacing them by the next one)
    dupli_frame = 0
    nb_keyframes = len(keyframes)-1
    print(f"Deleting I-frames... [0/{nb_keyframes}]",end="")
    for i in range(nb_keyframes):
        # extract the frames between two I-frames
        start_time = keyframes[i][1]
        nb_frames = os.path.join(dir_frames,"f%05d.raw")
        cmd = ["ffmpeg", "-y", "-ss", str(start_time),"-i", low_iframe_path, "-c:v", "copy"]
        if keyframes[i+1] is not None:
            cmd += ["-frames:v", str(keyframes[i+1][0]-keyframes[i][0])]
        cmd += ["-start_number", "0" ,nb_frames]
        subprocess.run(cmd, check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

        frames_names = sorted(os.listdir(dir_frames))
        frames_path = [os.path.join(dir_frames,f) for f in frames_names]     

        findex = 0
        if (i!=0): # keep the first I-frame
            findex = 1
            dupli_frame+=1
            os.remove(frames_path[0])
        
        while findex<len(frames_path):
            # concatenate
            with open(frames_path[findex], 'rb') as file:
                while True:
                    chunk = file.read(4096)
                    if not chunk:
                        break
                    merged_frame_file.write(chunk)

            if dupli_frame==0:
                # go to the next frame
                os.remove(frames_path[findex])
                findex+=1
            else:
                # put the same frame if (dupli_frame)
                dupli_frame-=1
        # display
        sys.stdout.write(f"\rDeleting I-frames... [{i+1}/{nb_keyframes}]")
        sys.stdout.flush()
    print("\n")
    merged_frame_file.close()
    os.remove(low_iframe_path)
    #endregion

    #region Reencode the video
    cmd = [
        "ffmpeg", "-i", merged_frame_path, "-i", input_file,
        "-map", "0:v:0", "-map", "1:a", "-c:v", "libx264",
        output_file
    ]
    subprocess.run(cmd)
    os.remove(merged_frame_path)
    #endregion

print("Finished, output at",output_file)
            

