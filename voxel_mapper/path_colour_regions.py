"""Deterministic observed-colour clustering; never a material classifier."""
import numpy as np


def rgb_to_lab(rgb):
    rgb=np.asarray(rgb,dtype=float)/255
    linear=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    xyz=linear@np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]]).T
    xyz/=np.array([.95047,1,1.08883])
    f=np.where(xyz>(6/29)**3,np.cbrt(xyz),xyz/(3*(6/29)**2)+4/29)
    return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],axis=-1)


def colour_regions(rgb,k=4):
    """Colour IDs only; callers retain coordinates and independent material labels."""
    values=np.asarray(rgb)
    if values.ndim!=2 or values.shape[1]!=3 or not len(values) or not np.isfinite(values).all() or np.any((values<0)|(values>255)):
        raise ValueError('Nonempty finite Nx3 RGB required')
    if type(k)is not int or not 1<=k<=16:raise ValueError('Bounded cluster count required')
    lab=rgb_to_lab(values);unique=np.unique(lab,axis=0);centres=[unique[0]]
    for _ in range(min(k,len(unique))-1):
        distance=np.min(np.sum((unique[:,None]-np.array(centres)[None])**2,axis=2),axis=1)
        centres.append(unique[np.argmax(distance)])
    centres=np.array(centres)
    for _ in range(50):
        labels=np.argmin(np.sum((lab[:,None]-centres[None])**2,axis=2),axis=1)
        updated=np.array([lab[labels==i].mean(axis=0)if np.any(labels==i)else c for i,c in enumerate(centres)])
        if np.allclose(updated,centres,atol=1e-6):break
        centres=updated
    labels=np.argmin(np.sum((lab[:,None]-centres[None])**2,axis=2),axis=1)
    return labels,centres
